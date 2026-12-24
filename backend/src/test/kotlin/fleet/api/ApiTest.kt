package fleet.api

import fleet.START
import fleet.TestClock
import fleet.model.AlertKind
import fleet.model.OrderState
import fleet.model.Place
import fleet.model.PumpState
import fleet.model.Telemetry
import fleet.queue.DeviceLink
import fleet.queue.Message
import fleet.queue.MessageQueue
import fleet.seconds
import fleet.store.FleetStore
import fleet.telemetry
import fleet.toMessage
import org.junit.jupiter.api.BeforeEach
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.boot.test.context.SpringBootTest
import org.springframework.boot.test.context.SpringBootTest.WebEnvironment.RANDOM_PORT
import org.springframework.boot.test.context.TestConfiguration
import org.springframework.boot.test.web.server.LocalServerPort
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Primary
import org.springframework.test.annotation.DirtiesContext
import org.springframework.test.annotation.DirtiesContext.ClassMode.AFTER_EACH_TEST_METHOD
import org.springframework.test.context.ActiveProfiles
import tools.jackson.databind.JsonNode
import tools.jackson.module.kotlin.jacksonObjectMapper
import java.net.URI
import java.net.http.HttpClient
import java.net.http.HttpRequest
import java.net.http.HttpResponse.BodyHandlers
import java.time.Instant
import java.util.Base64
import java.util.concurrent.CopyOnWriteArrayList
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

@SpringBootTest(webEnvironment = RANDOM_PORT)
@ActiveProfiles("test")
@DirtiesContext(classMode = AFTER_EACH_TEST_METHOD)
class ApiTest(
    @param:LocalServerPort private val port: Int,
    @param:Autowired private val queue: MessageQueue,
    @param:Autowired private val store: FleetStore,
    @param:Autowired private val clock: TestClock,
    @param:Autowired private val link: TestLink,
) {
    class TestLink : DeviceLink {
        val sent = CopyOnWriteArrayList<Message>()
        override fun send(message: Message) {
            sent += message
        }
    }

    @TestConfiguration
    class Time {
        @Bean
        @Primary
        fun testClock() = TestClock(START)

        @Bean
        @Primary
        fun testLink() = TestLink()
    }

    private val http = HttpClient.newHttpClient()
    private val json = jacksonObjectMapper()

    private class Answer(val status: Int, val type: String, val text: String, val retryAfter: String?)

    private fun request(path: String) = HttpRequest.newBuilder(URI("http://127.0.0.1:$port$path"))

    private fun send(request: HttpRequest.Builder): Answer {
        val answer = http.send(request.build(), BodyHandlers.ofString())
        val headers = answer.headers()
        val retryAfter = headers.firstValue("Retry-After").orElse(null)
        return Answer(answer.statusCode(), headers.firstValue("Content-Type").orElse(""), answer.body(), retryAfter)
    }

    private fun get(path: String) = send(request(path))

    private fun post(path: String, password: String? = null, body: String = ""): Answer {
        val request = request(path).POST(HttpRequest.BodyPublishers.ofString(body))
        if (body.isNotEmpty()) request.header("Content-Type", "application/json")
        if (password != null) {
            request.header("Authorization", "Basic " + Base64.getEncoder().encodeToString("operator:$password".toByteArray()))
        }
        return send(request)
    }

    private fun json(answer: Answer, status: Int = 200): JsonNode {
        assertEquals(status, answer.status, answer.text)
        return json.readTree(answer.text)
    }

    private fun waitUntil(what: String, condition: () -> Boolean) {
        val end = System.nanoTime() + 10_000_000_000
        while (!condition()) {
            assertTrue(System.nanoTime() < end, "Waited too long for: $what")
            Thread.sleep(5)
        }
    }

    private fun publish(vararg messages: Telemetry) {
        messages.forEach { queue.publish(it.toMessage()) }
        waitUntil("an empty queue") { queue.waiting == 0 }
    }

    @BeforeEach
    fun later() {
        clock.now = START + seconds(3600)
    }

    @Test
    fun `lists the devices with their newest state and open alerts`() {
        publish(telemetry(1, PumpState.JAMMED))
        val devices = json(get("/api/devices"))
        assertEquals(3, devices.size())
        val first = devices[0]
        assertEquals("wc-0001", first["id"].asString())
        assertEquals("JAMMED", first["state"].asString())
        assertEquals(13200, first["batteryMv"].asInt())
        assertEquals("JAMMED", first["alerts"].single().asString())
        assertTrue(first["online"].asBoolean())
        assertEquals<String>(clock.now.toString(), first["lastSeenAt"].asString())
        assertTrue(devices[1]["state"].isNull, "nothing heard from the second one yet")
    }

    @Test
    fun `shows one device, and says when it does not exist`() {
        assertEquals("wc-0002", json(get("/api/devices/wc-0002"))["id"].asString())
        for (path in listOf("/api/devices/wc-9999", "/api/devices/wc-9999/history")) {
            val missing = get(path)
            assertEquals(404, missing.status)
            assertEquals("application/problem+json", missing.type)
        }
    }

    @Test
    fun `shows the last 24 hours of a device in at most 300 points`() {
        clock.now = START + seconds(30_000)
        publish(*Array(1000) { telemetry(it + 1L) })
        val points = json(get("/api/devices/wc-0001/history"))
        assertTrue(points.size() in 200..300, "${points.size()} points")
        assertEquals("${telemetry(1000).measuredAt}", points[points.size() - 1]["at"].asString())
        assertEquals("WAITING", points[0]["state"].asString())

        val few = json(get("/api/devices/wc-0001/history?from=${START + seconds(60)}&to=${START + seconds(121)}"))
        assertEquals(listOf(60L, 90L, 120L), few.toList().map { Instant.parse(it["at"].asString()).epochSecond - START.epochSecond })
    }

    @Test
    fun `refuses a wrong period`() {
        assertEquals(400, get("/api/devices/wc-0001/history?from=yesterday").status)
        assertEquals(400, get("/api/devices/wc-0001/history?from=${START + seconds(1)}&to=$START").status)
    }

    @Test
    fun `lists open alerts, or the latest ones`() {
        publish(telemetry(1, PumpState.JAMMED), telemetry(2), telemetry(1, PumpState.DRY, deviceId = "wc-0002"))
        val open = json(get("/api/alerts?open=true")).single()
        assertEquals("wc-0002" to "NO_WATER", open["deviceId"].asString() to open["kind"].asString())
        assertEquals(listOf("NO_WATER", "JAMMED"), json(get("/api/alerts")).toList().map { it["kind"].asString() })
    }

    @Test
    fun `only the operator can accept an alert`() {
        publish(telemetry(1, PumpState.JAMMED))
        val path = "/api/alerts/${store.openAlerts().single().id}/accept"
        assertEquals(401, post(path).status)
        assertEquals(401, post(path, "wrong").status)
        assertEquals(null, store.openAlerts().single().acceptedAt)

        assertEquals("${clock.now}", json(post(path, "test-password"))["acceptedAt"].asString())
        assertEquals(404, post("/api/alerts/999/accept", "test-password").status)
        publish(telemetry(2))
        assertEquals(409, post(path, "test-password").status, "it is closed by now")
    }

    @Test
    fun `shows where a device is now, and how full its bag is`() {
        assertEquals(true, json(get("/api/devices/wc-0001"))["bagPercent"].isNull)
        publish(
            telemetry(1, PumpState.RUNNING, levelMm = 420),
            telemetry(2, PumpState.RUNNING, levelMm = 420, place = Place(-70, 15)),
        )
        val device = json(get("/api/devices/wc-0001"))
        assertEquals(50, device["bagPercent"].asInt())
        assertEquals(0, device["trashPictures"].asInt())
        assertEquals(-70 to 15, device["xMetres"].asInt() to device["yMetres"].asInt())
    }

    @Test
    fun `the operator sends a device somewhere, and sees how it ends`() {
        val path = "/api/devices/wc-0001/orders"
        val go = """{"kind": "GO", "place": {"xMetres": 120, "yMetres": -300}}"""
        assertEquals(401, post(path, body = go).status)
        assertEquals(emptyList(), link.sent)

        val order = json(post(path, "test-password", go), 201)
        assertEquals("SENT" to "operator", order["state"].asString() to order["by"].asString())
        assertEquals("devices/wc-0001/commands", link.sent.single().topic)

        val number = order["number"].asLong()
        publish(telemetry(1, order = number to OrderState.MOVING), telemetry(2, order = number to OrderState.ARRIVED))
        assertEquals("ARRIVED", json(get("/api/devices/wc-0001"))["order"]["state"].asString())
        assertEquals(number, json(get(path)).single()["number"].asLong())
    }

    @Test
    fun `sends a device to the pier, or stops it`() {
        val path = "/api/devices/wc-0001/orders"
        val pier = json(post(path, "test-password", """{"kind": "PIER"}"""), 201)["goTo"]
        assertEquals(0 to -385, pier["xMetres"].asInt() to pier["yMetres"].asInt())
        assertTrue(json(post(path, "test-password", """{"kind": "STOP"}"""), 201)["goTo"].isNull)
        assertEquals(listOf("GO 0 -385", "STOP"), link.sent.map { it.body.split(" ", limit = 3)[2] })
    }

    @Test
    fun `refuses an order that makes no sense`() {
        val land = """{"kind": "GO", "place": {"xMetres": 300, "yMetres": 300}}"""
        for (body in listOf(land, """{"kind": "GO"}""", """{"kind": "FLY"}""", "{}", "nonsense")) {
            assertEquals(400, post("/api/devices/wc-0001/orders", "test-password", body).status, body)
        }
        assertEquals(404, post("/api/devices/wc-9999/orders", "test-password", """{"kind": "STOP"}""").status)
        assertEquals(404, get("/api/devices/wc-9999/orders").status)
        assertEquals(emptyList(), link.sent)
    }

    @Test
    fun `the operator adds a device, and it appears at once`() {
        val place = """{"xMetres": -50, "yMetres": 60}"""
        assertEquals(401, post("/api/devices", body = place).status)
        val added = json(post("/api/devices", "test-password", place), 201)
        assertEquals("wc-0004" to "Box 4", added["id"].asString() to added["name"].asString())
        assertTrue(added["state"].isNull && added["online"].asBoolean(), "waiting for its first message")
        assertEquals(-50, json(get("/api/devices/wc-0004"))["xMetres"].asInt())
        assertEquals(400, post("/api/devices", "test-password", """{"xMetres": 900, "yMetres": 0}""").status, "on land")
        assertEquals(4, json(get("/api/numbers"))["devices"].asInt())
    }

    @Test
    fun `the operator can cut the connection of a device`() {
        assertEquals(401, post("/api/demo/cut/wc-0001").status)
        assertEquals(202, post("/api/demo/cut/wc-0001", "test-password").status)
        assertEquals(404, post("/api/demo/cut/wc-9999", "test-password").status)
    }

    @Test
    fun `the operator can crash the intake, and nothing is lost`() {
        assertEquals(401, post("/api/demo/crash").status)
        publish(telemetry(1))
        assertEquals(202, post("/api/demo/crash", "test-password").status)
        assertFalse(json(get("/api/numbers"))["listening"].asBoolean())
        queue.publish(telemetry(2).toMessage())
        assertEquals(1, json(get("/api/numbers"))["waiting"].asInt())

        waitUntil("the restart") { json(get("/api/numbers"))["listening"].asBoolean() }
        waitUntil("an empty queue") { queue.waiting == 0 }
        val numbers = json(get("/api/numbers"))
        assertEquals(2, numbers["saved"].asInt())
        assertEquals(0, numbers["missing"].asInt())
    }

    @Test
    fun `finds silent devices by itself`() {
        clock.now += seconds(91)
        waitUntil("the check") { store.openAlerts().size == 3 }
        assertEquals(setOf(AlertKind.OFFLINE), store.openAlerts().map { it.kind }.toSet())
        assertEquals(0, json(get("/api/numbers"))["online"].asInt())
    }

    @Test
    fun `sends everything at first, then only what changed`() {
        val answer = http.send(request("/api/live").build(), BodyHandlers.ofLines())
        assertTrue(answer.headers().firstValue("Content-Type").get().startsWith("text/event-stream"))
        answer.body().use { lines ->
            val events = lines.iterator().asSequence().filter { it.startsWith("data:") }
                .map { json.readTree(it.removePrefix("data:")) }.iterator()
            assertEquals(3, events.next()["devices"].size())

            publish(telemetry(1, PumpState.JAMMED, deviceId = "wc-0002"))
            val update = generateSequence { events.next() }.take(20).first { it["devices"].size() > 0 }
            assertEquals("wc-0002", update["devices"].single()["id"].asString())
            assertEquals("JAMMED", update["alerts"].single()["kind"].asString())
            assertEquals(1, update["numbers"]["saved"].asInt())
        }
    }

    @Test
    fun `everyone can open the page`() {
        val files = listOf(
            "/" to "text/html", "/app.js" to "text/javascript", "/box.js" to "text/javascript",
            "/draw.js" to "text/javascript", "/style.css" to "text/css", "/icon.svg" to "image/svg+xml",
        )
        for ((path, type) in files) {
            val answer = get(path)
            assertEquals(200, answer.status, path)
            assertTrue(answer.type.startsWith(type), "$path is ${answer.type}")
        }
    }

    @Test
    fun `after 5 wrong passwords the operator has to wait, and looking still works`() {
        repeat(5) { assertEquals(401, post("/api/demo/cut/wc-0001", "guess $it").status) }
        val refused = post("/api/demo/cut/wc-0001", "test-password")
        assertEquals(429, refused.status)
        assertEquals("60", refused.retryAfter)
        assertEquals(200, get("/api/devices").status)
        assertEquals(401, post("/api/demo/cut/wc-0001").status, "no password is not a guess")
    }

    @Test
    fun `an address that cannot be read is the visitor's mistake, not the server's`() {
        for (path in listOf("/api/alerts?=", "/api/devices/wc-0001/history?=%27")) {
            val refused = get(path)
            assertEquals(400, refused.status, path)
            assertEquals("application/problem+json", refused.type)
        }
    }

    @Test
    fun `the page may only load and send to its own server`() {
        val answer = http.send(request("/").build(), BodyHandlers.discarding())
        val rules = answer.headers().firstValue("Content-Security-Policy").get().split("; ").toSet()
        assertEquals(setOf("default-src 'self'", "base-uri 'none'", "form-action 'none'", "frame-ancestors 'none'"), rules)
    }

    @Test
    fun `is closed by default`() {
        assertEquals(200, get("/actuator/health").status)
        assertEquals(401, get("/actuator/prometheus").status)
        assertEquals(401, get("/anything").status)
        assertEquals(401, post("/api/devices").status)
    }
}
