package fleet.store

import fleet.model.Alert
import fleet.model.AlertKind
import fleet.model.Device
import fleet.model.DeviceStatus
import fleet.model.Order
import fleet.model.OrderReport
import fleet.model.Place
import fleet.model.Telemetry
import java.time.Instant

/**
 * What one message or one check changes for a device: its status, which alerts open and close at what time,
 * and what the device said about its newest order.
 */
data class Changes(
    val status: DeviceStatus,
    val open: Map<AlertKind, Instant> = emptyMap(),
    val close: Map<AlertKind, Instant> = emptyMap(),
    val order: OrderReport? = null,
)

/** [missing] messages were numbered by a device but never arrived. */
data class MessageCounts(val saved: Long, val missing: Long)

/**
 * Everything the server remembers. Each function is one transaction, and changes to one device never overlap.
 */
interface FleetStore {
    fun devices(): List<Device>

    fun device(id: String): Device?

    /** The new device gets the next free id and name. */
    fun addDevice(place: Place, at: Instant): Device

    /** Saves a message and the changes that follow from it. False when the message was already there. */
    fun save(message: Telemetry, decide: (DeviceStatus) -> Changes): Boolean

    /** Changes a device without a message. False when [decide] returns null. */
    fun update(deviceId: String, decide: (DeviceStatus) -> Changes?): Boolean

    fun status(deviceId: String): DeviceStatus

    /** Oldest first, [from] included and [to] excluded. */
    fun history(deviceId: String, from: Instant, to: Instant): List<Telemetry>

    fun openAlerts(): List<Alert>

    /** Newest first. */
    fun latestAlerts(most: Int): List<Alert>

    /** Null when there is no such alert. An alert that is closed or already accepted stays as it is. */
    fun acceptAlert(id: Long, at: Instant): Alert?

    /** The number is higher than that of every order before. */
    fun addOrder(deviceId: String, goTo: Place?, by: String, at: Instant, expiresAt: Instant): Order

    /** Newest first. */
    fun orders(deviceId: String, most: Int): List<Order>

    fun counts(): MessageCounts
}
