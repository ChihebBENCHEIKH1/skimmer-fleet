package fleet.store

import fleet.DEVICES
import fleet.START
import fleet.model.AlertKind
import fleet.model.AlertKind.BAG_FULL
import fleet.model.AlertKind.JAMMED
import fleet.model.Device
import fleet.model.DeviceStatus
import fleet.model.OrderReport
import fleet.model.OrderState
import fleet.model.OrderState.ARRIVED
import fleet.model.OrderState.MOVING
import fleet.model.OrderState.REPLACED
import fleet.model.OrderState.SENT
import fleet.model.Place
import fleet.model.Telemetry
import fleet.seconds
import fleet.telemetry
import java.time.Duration
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertFalse
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class InMemoryFleetStoreTest {
    private val store = InMemoryFleetStore(DEVICES, keep = Duration.ofHours(1))

    private fun save(message: Telemetry, open: Set<AlertKind> = emptySet(), close: Set<AlertKind> = emptySet()) =
        store.save(message) {
            val at = message.measuredAt
            Changes(DeviceStatus(message, at), open.associateWith { at }, close.associateWith { at })
        }

    @Test
    fun `saves a message once and skips the repeat without deciding again`() {
        assertTrue(save(telemetry(1)))
        val repeated = store.save(telemetry(1)) { error("must not be asked") }
        assertFalse(repeated)
        assertEquals(1, store.counts().saved)
        assertEquals(listOf(telemetry(1)), store.history("wc-0001", START, START + seconds(600)))
    }

    @Test
    fun `keeps the history in order of measuring, for one device`() {
        save(telemetry(3))
        save(telemetry(1))
        save(telemetry(2, deviceId = "wc-0002"))
        assertEquals(listOf(1L, 3L), store.history("wc-0001", START, START + seconds(600)).map { it.seq })
        assertEquals(listOf(1L), store.history("wc-0001", START + seconds(30), START + seconds(90)).map { it.seq })
    }

    @Test
    fun `counts missing messages until they arrive, for each start of the device`() {
        save(telemetry(1))
        save(telemetry(4))
        save(telemetry(2, boot = "ffff", measuredAt = START + seconds(200)))
        assertEquals(MessageCounts(saved = 3, missing = 3), store.counts())
        save(telemetry(3))
        save(telemetry(2))
        assertEquals(1, store.counts().missing)
    }

    @Test
    fun `forgets old history, and refuses a message that is older than that`() {
        save(telemetry(1))
        save(telemetry(200))
        assertEquals(listOf(200L), store.history("wc-0001", START, START + seconds(9000)).map { it.seq })
        assertFalse(save(telemetry(1)))
        assertEquals(2, store.counts().saved)
    }

    @Test
    fun `one open alert for each problem, and a new one after it was closed`() {
        save(telemetry(1), open = setOf(BAG_FULL))
        save(telemetry(2), open = setOf(BAG_FULL))
        val first = store.openAlerts().single()
        assertEquals(telemetry(1).measuredAt, first.openedAt)

        save(telemetry(3), close = setOf(BAG_FULL, JAMMED))
        assertEquals(emptyList(), store.openAlerts())
        save(telemetry(4), open = setOf(BAG_FULL))
        assertEquals(listOf(null, telemetry(3).measuredAt), store.latestAlerts(10).map { it.closedAt })
        assertEquals(1, store.latestAlerts(1).size)
    }

    @Test
    fun `accepts an alert once`() {
        save(telemetry(1), open = setOf(JAMMED))
        val id = store.openAlerts().single().id
        assertEquals(START, store.acceptAlert(id, START)?.acceptedAt)
        assertEquals(START, store.acceptAlert(id, START + seconds(60))?.acceptedAt)
        assertNull(store.acceptAlert(999, START))

        save(telemetry(2), close = setOf(JAMMED))
        val closed = assertNotNull(store.acceptAlert(id, START + seconds(90)))
        assertEquals(START, closed.acceptedAt)
        assertEquals(telemetry(2).measuredAt, closed.closedAt)
    }

    @Test
    fun `a failing decision changes nothing, so the message can be tried again`() {
        assertFailsWith<IllegalStateException> { store.save(telemetry(1)) { error("database problem") } }
        assertEquals(0, store.counts().saved)
        assertEquals(DeviceStatus(), store.status("wc-0001"))
        assertTrue(save(telemetry(1)))
    }

    @Test
    fun `updates a device without a message`() {
        assertFalse(store.update("wc-0001") { null })
        assertTrue(store.update("wc-0001") { Changes(it, open = mapOf(AlertKind.OFFLINE to START)) })
        assertEquals(AlertKind.OFFLINE, store.openAlerts().single().kind)
    }

    private fun report(number: Long, state: OrderState, second: Long) =
        store.update("wc-0001") { Changes(it, order = OrderReport(number, state, START + seconds(second))) }

    private fun order(deviceId: String = "wc-0001", goTo: Place? = Place(1, 2)) =
        store.addOrder(deviceId, goTo, "operator", START, START + seconds(120))

    private fun states() = store.orders("wc-0001", 10).map { it.state }

    @Test
    fun `an order goes from sent to its end, and remembers when`() {
        val order = order()
        assertEquals(listOf(order), store.orders("wc-0001", 10))
        assertEquals(SENT to START, order.state to order.stateSince)

        report(order.number, MOVING, 10)
        report(order.number, MOVING, 40)   // every message says it again
        assertEquals(order.copy(state = MOVING, stateSince = START + seconds(10)), store.orders("wc-0001", 10).single())
        report(order.number, ARRIVED, 70)
        assertEquals(START + seconds(70), store.orders("wc-0001", 10).single().stateSince)
    }

    @Test
    fun `a report about a newer order replaces the open ones before it`() {
        val (first, second, third, fourth) = List(4) { order() }
        val other = order("wc-0002")
        report(first.number, ARRIVED, 10)
        report(third.number, MOVING, 20)
        assertEquals(listOf(SENT, MOVING, REPLACED, ARRIVED), states())
        assertEquals(listOf(fourth, third, second, first).map { it.number }, store.orders("wc-0001", 10).map { it.number })
        assertEquals(1, store.orders("wc-0001", 1).size)
        assertEquals(listOf(other), store.orders("wc-0002", 10))
    }

    @Test
    fun `ignores a report about an order it does not know`() {
        report(99, MOVING, 10)
        assertEquals(emptyList(), store.orders("wc-0001", 10))
    }

    @Test
    fun `adds a device with the next id`() {
        val added = store.addDevice(Place(-30, 40), START)
        assertEquals(Device("wc-0003", "Box 3", Place(-30, 40), START), added)
        assertEquals("wc-0004", store.addDevice(Place(0, 0), START).id)
        assertEquals(listOf("wc-0001", "wc-0002", "wc-0003", "wc-0004"), store.devices().map { it.id })
        assertTrue(save(telemetry(1, deviceId = "wc-0003")))
    }

    @Test
    fun `knows its devices`() {
        assertEquals("Box 2", store.device("wc-0002")?.name)
        assertNull(store.device("wc-9999"))
    }
}
