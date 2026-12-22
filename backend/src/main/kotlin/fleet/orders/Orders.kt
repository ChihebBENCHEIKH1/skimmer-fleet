package fleet.orders

import fleet.model.Order
import fleet.model.Place
import fleet.queue.DeviceLink
import fleet.queue.Message
import fleet.store.FleetStore
import java.time.Clock
import java.time.Duration

/** Tells devices where to go. The device decides whether it can. */
class Orders(
    private val store: FleetStore,
    private val link: DeviceLink,
    private val clock: Clock,
    private val lasts: Duration = Duration.ofMinutes(2),
    private val onChange: (deviceId: String) -> Unit = {},
) {
    fun go(deviceId: String, place: Place, by: String): Order = give(deviceId, place, by)

    fun stop(deviceId: String, by: String): Order = give(deviceId, null, by)

    /** Stored first: if the server dies before sending, the order is on record and simply gets no answer. */
    private fun give(deviceId: String, goTo: Place?, by: String): Order {
        val now = clock.instant()
        val order = store.addOrder(deviceId, goTo, by, now, now + lasts)
        val what = if (goTo == null) "STOP" else "GO ${goTo.xMetres} ${goTo.yMetres}"
        link.send(Message("devices/$deviceId/commands", "${order.number} ${order.expiresAt.toEpochMilli()} $what"))
        onChange(deviceId)
        return order
    }
}
