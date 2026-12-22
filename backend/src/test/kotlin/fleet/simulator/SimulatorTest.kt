package fleet.simulator

import fleet.START
import fleet.TestClock
import fleet.intake.Intake
import fleet.intake.MessageReader
import fleet.model.AlertKind
import fleet.model.Lake
import fleet.model.OrderState
import fleet.model.PumpState
import fleet.orders.Orders
import fleet.queue.InMemoryMessageQueue
import fleet.queue.Message
import fleet.seconds
import fleet.store.InMemoryFleetStore
import io.micrometer.core.instrument.simple.SimpleMeterRegistry
import java.nio.file.Path
import java.time.Duration
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

private const val SPEED = 1200
private val PROGRAM = Path.of("../simulator/fleet")

class SimulatorTest {
    @Test
    fun `every message of the real C program arrives once, even with crashes on the way`() {
        val hours = 12L
        val clock = TestClock(START + Duration.ofHours(hours))
        val devices = demoFleet(100)
        val queue = InMemoryMessageQueue()
        val store = InMemoryFleetStore(devices, keep = Duration.ofDays(1))
        val intake = Intake(queue, store, clock, SimpleMeterRegistry())
        val sent = ArrayList<Message>()

        intake.start()
        Simulator(PROGRAM, { devices }, START, speed = 0, seconds = hours * 3600).run { message ->
            sent += message
            queue.publish(message)
            if (sent.size % 40_000 == 0) {
                intake.crash()
                intake.start()
            }
        }
        val end = System.nanoTime() + 30_000_000_000
        while (queue.waiting > 0 && System.nanoTime() < end) Thread.sleep(10)
        intake.crash()

        val different = sent.toSet()
        assertTrue(different.size > 140_000, "sent ${different.size}")
        assertTrue(sent.size > different.size, "the devices repeat messages after a lost connection")
        assertEquals(0, queue.waiting)
        assertEquals(0, queue.refused)
        assertEquals(different.size.toLong(), store.counts().saved)
        assertEquals(0, store.counts().missing)

        val reader = MessageReader(clock)
        val newest = different.map(reader::read).groupBy { it.deviceId }.mapValues { (_, all) -> all.maxBy { it.measuredAt } }
        assertEquals(newest, devices.associate { it.id to store.status(it.id).latest })
        val open = store.openAlerts().associate { it.deviceId to it.kind }
        assertEquals(newest.mapNotNull { (id, last) -> last.state.alert?.let { id to it } }.toMap(), open)
        assertTrue(newest.values.any { it.state == PumpState.BAG_FULL })

        // The estimate against the real C bag: just before a bag is full, the server should say about 90 %.
        val full = store.devices().map { store.status(it.id) }.filter { it.latest?.state == PumpState.BAG_FULL }
        assertTrue(full.isNotEmpty() && full.all { it.bagPercent == 100 })
    }

    @Test
    fun `a full device goes to the pier, where someone empties it`() {
        val clock = FastClock(START, SPEED)
        val queue = InMemoryMessageQueue()
        val store = InMemoryFleetStore(demoFleet(100), keep = Duration.ofDays(1))
        val intake = Intake(queue, store, clock, SimpleMeterRegistry())
        val simulator = Simulator(PROGRAM, store::devices, START, SPEED)
        val orders = Orders(store, simulator::send, clock, lasts = Duration.ofHours(1))
        intake.start()
        val runner = Thread.ofPlatform().daemon().start { simulator.run(queue::publish) }
        try {
            val alert = waitFor("a full bag close to the pier") {
                store.openAlerts().find { alert ->
                    alert.kind == AlertKind.BAG_FULL &&
                        clock.instant() < alert.openedAt + Duration.ofMinutes(10) &&
                        store.status(alert.deviceId).latest!!.let { it.place.metresTo(Lake.PIER) < 400 && it.batteryMv > 12_300 }
                }
            }
            orders.go(alert.deviceId, Lake.PIER, "operator")
            val emptied = waitFor("an empty bag") {
                store.status(alert.deviceId).takeIf { it.latest!!.state != PumpState.BAG_FULL }
            }
            assertEquals(0, emptied.bagPercent)
            assertEquals(OrderState.ARRIVED, store.orders(alert.deviceId, 1).single().state)
            val last = checkNotNull(emptied.latest)
            assertTrue(last.place.metresTo(Lake.PIER) <= 5, "$last")
            // Without the trip, nobody comes in the first hour.
            assertTrue(last.measuredAt < alert.openedAt + Duration.ofHours(1), "$alert, $last")
        } finally {
            simulator.stop()
            runner.join()
            intake.crash()
        }
    }

    private fun <T : Any> waitFor(what: String, find: () -> T?): T {
        val end = System.nanoTime() + 30_000_000_000
        while (true) {
            find()?.let { return it }
            assertTrue(System.nanoTime() < end, "Waited too long for $what")
            Thread.sleep(2)
        }
    }

    @Test
    fun `says so when the program fails`() {
        val wrong = Simulator(PROGRAM, { emptyList() }, START, speed = -1, seconds = seconds(1).toSeconds())
        assertFailsWith<IllegalStateException> { wrong.run { } }
    }
}
