package fleet.intake

import fleet.model.DeviceStatus
import fleet.model.PumpState.BAG_FULL
import fleet.model.PumpState.RUNNING
import fleet.model.Telemetry
import kotlin.math.roundToInt

/** Water level while pumping. A fuller bag slows the water, so the pump empties the bin further. */
private const val EMPTY_BAG_MM = 460
private const val FULL_BAG_MM = 380   // BLOCKED_LEVEL_MM in firmware/pump_control.c

/** Only the device decides that its bag is full, so an estimate never says so. */
private const val MOST_ESTIMATED = 90

/** How full the bag is after a new [message], in steps of 10. Null as long as nobody can know. */
fun bagPercent(before: DeviceStatus, message: Telemetry): Int? {
    val last = before.latest?.takeIf { it.boot == message.boot }
    return when (message.state) {
        BAG_FULL -> 100
        // The first message after the start is too early: the water is still going down.
        RUNNING if last?.state == RUNNING -> estimate(message.levelMm)
        // Someone reset the device, which they do after emptying it. After a restart it only forgot.
        else -> if (last?.state == BAG_FULL) 0 else before.bagPercent
    }
}

private fun estimate(levelMm: Int): Int {
    val share = (EMPTY_BAG_MM - levelMm) / (EMPTY_BAG_MM - FULL_BAG_MM).toDouble()
    return ((share * 10).roundToInt() * 10).coerceIn(0, MOST_ESTIMATED)
}
