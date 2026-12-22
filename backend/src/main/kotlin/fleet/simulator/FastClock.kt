package fleet.simulator

import java.time.Clock
import java.time.Instant
import java.time.ZoneId
import java.time.ZoneOffset

/** The server's clock when the devices are simulated: [speed] seconds pass in one real second. */
class FastClock(
    private val start: Instant,
    private val speed: Int,
    private val nanoTime: () -> Long = System::nanoTime,
) : Clock() {
    private val begin = nanoTime()

    override fun instant(): Instant = start.plusNanos((nanoTime() - begin) * speed)

    override fun getZone(): ZoneId = ZoneOffset.UTC

    override fun withZone(zone: ZoneId): Clock = error("Only UTC")
}
