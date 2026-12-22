package fleet.model

import java.time.Instant

enum class AlertKind { BAG_FULL, JAMMED, NO_WATER, SENSOR_FAULT, LOW_BATTERY, OFFLINE }

data class Alert(
    val id: Long,
    val deviceId: String,
    val kind: AlertKind,
    val openedAt: Instant,
    val acceptedAt: Instant? = null,
    val closedAt: Instant? = null,
)
