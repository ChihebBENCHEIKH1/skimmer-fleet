package fleet.model

import java.time.Instant

/** Same names as `pump_state_t` in `firmware/pump_control.h`. */
enum class PumpState(val alert: AlertKind? = null) {
    WAITING,
    RUNNING,
    RESTING,
    LOW_BATTERY(AlertKind.LOW_BATTERY),
    BAG_FULL(AlertKind.BAG_FULL),
    DRY(AlertKind.NO_WATER),
    JAMMED(AlertKind.JAMMED),
    SENSOR_FAULT(AlertKind.SENSOR_FAULT),
}

/** One message from a device. [boot] changes at every restart and [seq] counts up from 1 after it. */
data class Telemetry(
    val deviceId: String,
    val boot: String,
    val seq: Long,
    val measuredAt: Instant,
    val state: PumpState,
    val levelMm: Int,
    val currentMa: Int,
    val batteryMv: Int,
    val trashPictures: Int,
    val place: Place,
    val order: OrderReport? = null,
)
