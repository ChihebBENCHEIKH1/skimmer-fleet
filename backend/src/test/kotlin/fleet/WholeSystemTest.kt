package fleet

import fleet.queue.MessageQueue
import fleet.store.FleetStore
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.boot.test.context.SpringBootTest
import org.springframework.boot.test.context.SpringBootTest.WebEnvironment.RANDOM_PORT
import org.springframework.boot.test.web.server.LocalServerPort
import org.springframework.test.annotation.DirtiesContext
import tools.jackson.databind.JsonNode
import tools.jackson.module.kotlin.jacksonObjectMapper
import java.net.URI
import java.net.http.HttpClient
import java.net.http.HttpRequest
import java.net.http.HttpResponse.BodyHandlers
import java.util.Base64
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

/** The real settings, with the real C devices. */
@SpringBootTest(webEnvironment = RANDOM_PORT, properties = ["fleet.operator-password=test-password"])
@DirtiesContext
class WholeSystemTest(
    @param:LocalServerPort private val port: Int,
    @param:Autowired private val store: FleetStore,
    @param:Autowired private val queue: MessageQueue,
) {
    private val http = HttpClient.newHttpClient()
    private val json = jacksonObjectMapper()

    private fun waitUntil(what: String, condition: () -> Boolean) {
        val end = System.nanoTime() + 20_000_000_000
        while (!condition()) {
            assertTrue(System.nanoTime() < end, "Waited too long for $what")
            Thread.sleep(20)
        }
    }

    private fun get(path: String): JsonNode =
        json.readTree(http.send(HttpRequest.newBuilder(URI("http://127.0.0.1:$port$path")).build(), BodyHandlers.ofString()).body())

    private fun post(path: String, body: String): JsonNode {
        val request = HttpRequest.newBuilder(URI("http://127.0.0.1:$port$path"))
            .header("Authorization", "Basic " + Base64.getEncoder().encodeToString("operator:test-password".toByteArray()))
            .header("Content-Type", "application/json")
            .POST(HttpRequest.BodyPublishers.ofString(body))
        val answer = http.send(request.build(), BodyHandlers.ofString())
        assertEquals(201, answer.statusCode(), answer.body())
        return json.readTree(answer.body())
    }

    @Test
    fun `the simulated devices arrive in the store, and a new one goes where it is sent`() {
        waitUntil("1000 messages") { store.counts().saved >= 1000 }
        assertEquals(100, store.devices().count { store.status(it.id).latest != null })
        assertEquals(0, queue.refused)
        assertEquals(0, store.counts().missing)

        val id = post("/api/devices", """{"xMetres": 10, "yMetres": 200}""")["id"].asString()
        assertEquals("wc-0101", id)
        waitUntil("its first message") { !get("/api/devices/$id")["state"].isNull }

        post("/api/devices/$id/orders", """{"kind": "GO", "place": {"xMetres": 10, "yMetres": 170}}""")
        waitUntil("the end of the trip") { get("/api/devices/$id")["order"]["state"].asString() == "ARRIVED" }
        val device = get("/api/devices/$id")
        assertTrue(device["yMetres"].asInt() in 167..173, "$device")
    }
}
