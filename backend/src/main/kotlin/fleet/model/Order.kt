package fleet.model

import java.time.Instant

/**
 * How far an order has come. Only the device knows, so it says so in every message.
 * The names are those of `move_result_t` in `firmware/move_control.h`, except for the first and the last.
 */
enum class OrderState(val saidByDevice: Boolean = true) {
    /** On its way. The device has not answered yet. */
    SENT(saidByDevice = false),
    MOVING,
    ARRIVED,
    STOPPED,
    EXPIRED,
    LOW_BATTERY,
    NO_POSITION,
    GAVE_UP,

    /** The device only knows about a newer one. */
    REPLACED(saidByDevice = false),
}

/** What a device says about the newest order it knows. */
data class OrderReport(val number: Long, val state: OrderState, val at: Instant)

/** [goTo] is null for "stop where you are". After [expiresAt] the device does not start moving any more. */
data class Order(
    val number: Long,
    val deviceId: String,
    val goTo: Place?,
    val by: String,
    val sentAt: Instant,
    val expiresAt: Instant,
    val state: OrderState = OrderState.SENT,
    val stateSince: Instant = sentAt,
)
