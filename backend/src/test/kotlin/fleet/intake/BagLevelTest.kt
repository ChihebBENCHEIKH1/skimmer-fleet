package fleet.intake

import fleet.START
import fleet.model.DeviceStatus
import fleet.model.PumpState
import fleet.model.PumpState.BAG_FULL
import fleet.model.PumpState.RUNNING
import fleet.model.PumpState.WAITING
import fleet.model.Telemetry
import fleet.telemetry
import kotlin.test.Test
import kotlin.test.assertEquals

class BagLevelTest {
    private fun after(vararg messages: Telemetry): Int? =
        messages.fold(DeviceStatus()) { status, message -> onMessage(status, message, START).status }.bagPercent

    private fun pumping(seq: Long, levelMm: Int) = telemetry(seq, RUNNING, levelMm = levelMm)

    @Test
    fun `the water level while pumping tells how full the bag is`() {
        for ((level, percent) in listOf(475 to 0, 460 to 0, 452 to 10, 420 to 50, 400 to 80, 388 to 90)) {
            assertEquals(percent, after(pumping(1, 510), pumping(2, level)), "at $level mm")
        }
    }

    @Test
    fun `only the device itself says that the bag is full`() {
        assertEquals(90, after(pumping(1, 380), pumping(2, 380)))
        assertEquals(100, after(pumping(1, 380), telemetry(2, BAG_FULL)))
    }

    @Test
    fun `nothing is known before the water has settled`() {
        assertEquals(null, after(telemetry(1), pumping(2, 505)))
        assertEquals(50, after(pumping(1, 420), pumping(2, 420), telemetry(3), pumping(4, 505)))
        assertEquals(null, after(pumping(1, 420), telemetry(2, RUNNING, boot = "ffff", levelMm = 505)))
    }

    @Test
    fun `the last estimate stays while the pump is off`() {
        for (state in PumpState.entries - RUNNING - BAG_FULL) {
            assertEquals(50, after(pumping(1, 420), pumping(2, 420), telemetry(3, state)), "$state")
        }
    }

    @Test
    fun `a full bag that is reset was emptied, but a restart empties nothing`() {
        assertEquals(0, after(telemetry(1, BAG_FULL), telemetry(2, WAITING)))
        assertEquals(100, after(telemetry(1, BAG_FULL), telemetry(2, WAITING, boot = "ffff")))
    }

    @Test
    fun `a late message changes nothing`() {
        assertEquals(50, after(pumping(1, 420), pumping(5, 420), pumping(3, 460)))
    }
}
