package fleet.simulator

import fleet.START
import fleet.model.Lake
import fleet.seconds
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class DemoTest {
    @Test
    fun `the clock runs faster than real time`() {
        var nanos = 5_000L
        val clock = FastClock(START, speed = 60) { nanos }
        assertEquals(START, clock.instant())
        nanos += 1_500_000_000
        assertEquals(START + seconds(90), clock.instant())
    }

    @Test
    fun `the fleet has the names of the simulator and does not overlap on the lake`() {
        val fleet = demoFleet(100)
        assertEquals("wc-0001", fleet.first().id)
        assertEquals("wc-0100", fleet.last().id)
        assertEquals(100, fleet.map { it.name }.toSet().size)
        for (one in fleet) {
            assertTrue(Lake.hasWaterAt(one.place))
            for (other in fleet - one) {
                assertTrue(one.place.metresTo(other.place) > 40, "$one and $other are too close")
            }
        }
    }
}
