package fleet.intake

import fleet.DEVICES
import fleet.START
import fleet.TestClock
import fleet.model.AlertKind
import fleet.model.DeviceStatus
import fleet.model.Place
import fleet.model.PumpState
import fleet.model.Telemetry
import fleet.queue.InMemoryMessageQueue
import fleet.queue.Message
import fleet.seconds
import fleet.store.Changes
import fleet.store.FleetStore
import fleet.store.InMemoryFleetStore
import fleet.telemetry
import fleet.toMessage
import io.micrometer.core.instrument.simple.SimpleMeterRegistry
import java.time.Duration
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit.MILLISECONDS
import java.util.concurrent.TimeUnit.SECONDS
import java.util.concurrent.atomic.AtomicInteger
import kotlin.test.AfterTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull
import kotlin.test.assertTrue

class IntakeTest {
    private val clock = TestClock(START + seconds(3600))
    private val queue = InMemoryMessageQueue()
    private val store = InMemoryFleetStore(DEVICES, keep = Duration.ofDays(1))
    private val meters = SimpleMeterRegistry()
    private val changed = ConcurrentLinkedQueue<String>()
    private var intake = intake(store)

    private fun intake(store: FleetStore, workers: Int = 1) =
        Intake(queue, store, clock, meters, workers) { changed += it }

    @AfterTest
    fun stop() = intake.crash()

    private fun publish(vararg messages: Telemetry) = messages.forEach { queue.publish(it.toMessage()) }

    private fun messages(result: String) = meters.counter("fleet.messages", "result", result).count().toInt()

    private fun waitUntil(what: String, condition: () -> Boolean) {
        val end = System.nanoTime() + 10_000_000_000
        while (!condition()) {
            assertTrue(System.nanoTime() < end, "Waited too long for: $what")
            Thread.sleep(5)
        }
    }

    private fun waitUntilEmpty() = waitUntil("an empty queue") { queue.waiting == 0 }

    @Test
    fun `saves messages, skips repeats and reports the changed device`() {
        intake.start()
        publish(telemetry(1), telemetry(1), telemetry(2))
        waitUntilEmpty()
        assertEquals(2, store.counts().saved)
        assertEquals(telemetry(2), store.status("wc-0001").latest)
        assertEquals(clock.now, store.status("wc-0001").lastSeenAt)
        assertEquals(2 to 1, messages("saved") to messages("repeated"))
        assertEquals(setOf("wc-0001"), changed.toSet())
    }

    @Test
    fun `puts unreadable messages and unknown devices aside, and carries on`() {
        intake.start()
        queue.publish(Message("devices/wc-0001/telemetry", "not json"))
        publish(telemetry(1, deviceId = "wc-9999"), telemetry(1))
        waitUntilEmpty()
        assertEquals(1, store.counts().saved)
        assertEquals(2, queue.refused)
        assertEquals(2, messages("refused"))
    }

    @Test
    fun `tries again when the database fails for a moment`() {
        val failures = AtomicInteger(3)
        intake = intake(object : FleetStore by store {
            override fun save(message: Telemetry, decide: (DeviceStatus) -> Changes): Boolean {
                check(failures.getAndDecrement() <= 0) { "database is down" }
                return store.save(message, decide)
            }
        })
        intake.start()
        publish(telemetry(1))
        waitUntilEmpty()
        assertEquals(1, store.counts().saved)
        assertEquals(3, messages("retried"))
        assertEquals(0, queue.refused)
    }

    @Test
    fun `survives a database that is down for a second`() {
        val backAt = System.nanoTime() + 1_000_000_000
        intake = intake(object : FleetStore by store {
            override fun save(message: Telemetry, decide: (DeviceStatus) -> Changes): Boolean {
                check(System.nanoTime() > backAt) { "database is down" }
                return store.save(message, decide)
            }
        })
        intake.start()
        publish(telemetry(1))
        waitUntilEmpty()
        assertEquals(1, store.counts().saved)
        assertEquals(0, queue.refused)
    }

    @Test
    fun `a crash between saving and confirming loses nothing and saves nothing twice`() {
        lateinit var crashing: Intake
        crashing = intake(object : FleetStore by store {
            override fun save(message: Telemetry, decide: (DeviceStatus) -> Changes): Boolean {
                val saved = store.save(message, decide)
                if (message.seq == 50L) crashing.crash()
                return saved
            }
        })
        publish(*Array(100) { telemetry(it + 1L) })
        crashing.start()
        waitUntil("the crash") { crashing.listeningSince == null && store.counts().saved == 50L }
        Thread.sleep(50)
        assertEquals(51, queue.waiting, "message 50 is saved, but not confirmed")

        intake.start()
        waitUntilEmpty()
        assertEquals(100, store.counts().saved)
        assertEquals(0, store.counts().missing)
        assertEquals(1, messages("repeated"))
    }

    @Test
    fun `several workers still open one alert, and keep the newest state`() {
        intake = intake(store, workers = 8)
        val problem = Array(2000) { telemetry(it + 1L, PumpState.JAMMED, measuredAt = START + Duration.ofMillis(it + 1L)) }
        problem.shuffle()
        publish(*problem)
        intake.start()
        waitUntilEmpty()
        assertEquals(1, store.latestAlerts(100).size)
        assertEquals(2000, store.status("wc-0001").latest?.seq)
        assertEquals(2000, store.counts().saved)
    }

    @Test
    fun `handles the messages of a device in the order they came, even when the first one is slow`() {
        val firstStarted = CountDownLatch(1)
        val secondSaved = CountDownLatch(1)
        intake = Intake(queue, object : FleetStore by store {
            override fun save(message: Telemetry, decide: (DeviceStatus) -> Changes): Boolean {
                if (message.seq == 1L) {
                    firstStarted.countDown()
                    secondSaved.await(500, MILLISECONDS)   // time enough for a second worker to overtake
                }
                return store.save(message, decide).also { if (message.seq == 2L) secondSaved.countDown() }
            }
        }, clock, meters)
        intake.start()
        publish(telemetry(1, PumpState.JAMMED))
        assertTrue(firstStarted.await(10, SECONDS))
        publish(telemetry(2))
        waitUntilEmpty()
        val alert = store.latestAlerts(10).singleOrNull()
        assertEquals(AlertKind.JAMMED, alert?.kind, "the short problem is on record")
        assertEquals(telemetry(2).measuredAt, alert?.closedAt)
    }

    @Test
    fun `finds silent devices, but not while the intake is down`() {
        val check = OfflineCheck(store, intake, clock) { changed += it }
        clock.now += seconds(1000)
        check.run()
        assertEquals(emptyList(), store.openAlerts())

        intake.start()
        assertEquals(clock.now, intake.listeningSince)
        clock.now += seconds(60)
        publish(telemetry(1))
        waitUntilEmpty()
        clock.now += seconds(45)
        changed.clear()
        repeat(2) { check.run() }
        assertEquals(listOf("wc-0002" to AlertKind.OFFLINE), store.openAlerts().map { it.deviceId to it.kind })
        assertEquals(listOf("wc-0002"), changed.toList())

        intake.crash()
        assertNull(intake.listeningSince)
    }

    @Test
    fun `a new device has time to send its first message`() {
        intake.start()
        clock.now += seconds(1000)
        val added = store.addDevice(Place(0, 0), clock.now)
        val check = OfflineCheck(store, intake, clock)
        clock.now += seconds(89)
        check.run()
        assertTrue(store.status(added.id).online)
        clock.now += seconds(1)
        check.run()
        assertTrue(store.openAlerts().any { it.deviceId == added.id })
    }

    @Test
    fun `a device that comes back with stored messages was away until it came back`() {
        intake.start()
        publish(telemetry(1))
        waitUntilEmpty()
        clock.now += seconds(600)
        val lost = clock.now
        OfflineCheck(store, intake, clock).run()

        clock.now += seconds(300)
        publish(telemetry(2), telemetry(3))   // measured long before the alert was opened
        waitUntilEmpty()
        val alert = store.latestAlerts(10).single { it.deviceId == "wc-0001" }
        assertEquals(AlertKind.OFFLINE, alert.kind)
        assertEquals(lost to clock.now, alert.openedAt to alert.closedAt)
    }
}
