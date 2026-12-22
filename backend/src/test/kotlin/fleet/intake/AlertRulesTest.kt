package fleet.intake

import fleet.START
import fleet.model.AlertKind
import fleet.model.DeviceStatus
import fleet.model.OrderState
import fleet.model.PumpState
import fleet.seconds
import fleet.telemetry
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull

class AlertRulesTest {
    private val now = START + seconds(500)

    @Test
    fun `a problem opens its alert and closes all others`() {
        val message = telemetry(5, PumpState.DRY)
        val changes = onMessage(DeviceStatus(telemetry(4), START), message, now)
        assertEquals(DeviceStatus(message, now, online = true), changes.status)
        assertEquals(mapOf(AlertKind.NO_WATER to message.measuredAt), changes.open)
        assertEquals(AlertKind.entries.toSet() - AlertKind.NO_WATER, changes.close.keys)
        assertEquals(message.measuredAt, changes.close[AlertKind.BAG_FULL])
        assertEquals(now, changes.close[AlertKind.OFFLINE])
    }

    @Test
    fun `a healthy device closes everything`() {
        val changes = onMessage(DeviceStatus(), telemetry(1, PumpState.RUNNING), now)
        assertEquals(emptyMap(), changes.open)
        assertEquals(AlertKind.entries.toSet(), changes.close.keys)
    }

    @Test
    fun `a late message only shows that the device is connected again`() {
        val latest = telemetry(9, PumpState.RUNNING)
        val changes = onMessage(DeviceStatus(latest, START, online = false), telemetry(5, PumpState.JAMMED), now)
        assertEquals(DeviceStatus(latest, now, online = true), changes.status)
        assertEquals(emptyMap(), changes.open)
        assertEquals(mapOf(AlertKind.OFFLINE to now), changes.close)
    }

    @Test
    fun `passes on what the device says about its order, but not from a late message`() {
        val message = telemetry(5, order = 7L to OrderState.MOVING)
        assertEquals(message.order, onMessage(DeviceStatus(telemetry(4), START), message, now).order)
        assertNull(onMessage(DeviceStatus(telemetry(6), START), message, now).order)
    }

    @Test
    fun `silence for 90 seconds means offline, once`() {
        val status = DeviceStatus(telemetry(1), lastSeenAt = START)
        assertNull(onSilence(status, START + seconds(89), listeningSince = START - seconds(1000)))
        val changes = assertNotNull(onSilence(status, START + seconds(90), listeningSince = START - seconds(1000)))
        assertEquals(mapOf(AlertKind.OFFLINE to START + seconds(90)), changes.open)
        assertEquals(status.copy(online = false), changes.status)
        assertNull(onSilence(changes.status, START + seconds(120), listeningSince = START - seconds(1000)))
    }

    @Test
    fun `silence only counts while the server is listening`() {
        val status = DeviceStatus(telemetry(1), lastSeenAt = START)
        val restarted = START + seconds(3600)
        assertNull(onSilence(status, restarted + seconds(89), listeningSince = restarted))
        assertNotNull(onSilence(status, restarted + seconds(90), listeningSince = restarted))
        assertNotNull(onSilence(DeviceStatus(), restarted + seconds(90), listeningSince = restarted))
    }
}
