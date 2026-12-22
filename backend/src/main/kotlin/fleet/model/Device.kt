package fleet.model

import java.time.Instant

/** A registered device and the place where it was put into the water. */
data class Device(val id: String, val name: String, val place: Place, val addedAt: Instant = Instant.EPOCH)

/**
 * What the server knows about a device. It counts as online until it has been silent for too long.
 * [bagPercent] is an estimate, and null until the device has pumped for a while.
 */
data class DeviceStatus(
    val latest: Telemetry? = null,
    val lastSeenAt: Instant? = null,
    val online: Boolean = true,
    val bagPercent: Int? = null,
)
