package fleet.api

import fleet.SimulatorRunner
import fleet.api.OrderKind.GO
import fleet.api.OrderKind.PIER
import fleet.api.OrderKind.STOP
import fleet.intake.CLOCK_ERROR
import fleet.model.Lake
import fleet.model.Order
import fleet.model.Place
import fleet.model.PumpState
import fleet.model.Telemetry
import fleet.orders.Orders
import fleet.store.FleetStore
import org.springframework.http.HttpStatus.BAD_REQUEST
import org.springframework.http.HttpStatus.CONFLICT
import org.springframework.http.HttpStatus.CREATED
import org.springframework.http.HttpStatus.NOT_FOUND
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RequestParam
import org.springframework.web.bind.annotation.ResponseStatus
import org.springframework.web.bind.annotation.RestController
import org.springframework.web.server.ResponseStatusException
import java.security.Principal
import java.time.Clock
import java.time.Duration
import java.time.Instant

private const val MOST_POINTS = 300
private const val MOST_ORDERS = 20
private const val MOST_DEVICES = 1000   // as in simulator/fleet.c
private val DEFAULT_PERIOD: Duration = Duration.ofHours(24)

data class HistoryPoint(val at: Instant, val batteryMv: Int, val state: PumpState)

enum class OrderKind { GO, PIER, STOP }

data class OrderRequest(val kind: OrderKind, val place: Place? = null)

@RestController
@RequestMapping("/api/devices")
class DeviceController(
    private val views: Views,
    private val store: FleetStore,
    private val orders: Orders,
    private val simulator: SimulatorRunner,
    private val live: LiveUpdates,
    private val clock: Clock,
) {
    @GetMapping
    fun all(): List<DeviceView> = views.devices()

    @GetMapping("/{id}")
    fun one(@PathVariable id: String): DeviceView = views.devices(setOf(id)).singleOrNull() ?: throw notFound(id)

    /** Registers a new device. In the demo somebody then switches it on at once. */
    @PostMapping
    @ResponseStatus(CREATED)
    fun add(@RequestBody place: Place): DeviceView {
        needWater(place)
        if (store.devices().size >= MOST_DEVICES) throw ResponseStatusException(CONFLICT, "The simulator is full")
        val device = store.addDevice(place, clock.instant())
        live.changed(device.id)
        simulator.switchOn(device)
        return one(device.id)
    }

    @GetMapping("/{id}/orders")
    fun orders(@PathVariable id: String): List<Order> {
        store.device(id) ?: throw notFound(id)
        return store.orders(id, MOST_ORDERS)
    }

    @PostMapping("/{id}/orders")
    @ResponseStatus(CREATED)
    fun order(@PathVariable id: String, @RequestBody wanted: OrderRequest, operator: Principal): Order {
        store.device(id) ?: throw notFound(id)
        return when (wanted.kind) {
            STOP -> orders.stop(id, operator.name)
            PIER -> orders.go(id, Lake.PIER, operator.name)
            GO -> {
                val place = wanted.place ?: throw ResponseStatusException(BAD_REQUEST, "'place' is missing")
                needWater(place)
                orders.go(id, place, operator.name)
            }
        }
    }

    /** At most 300 points, evenly picked. The newest one is always there. */
    @GetMapping("/{id}/history")
    fun history(
        @PathVariable id: String,
        @RequestParam from: Instant?,
        @RequestParam to: Instant?,
    ): List<HistoryPoint> {
        store.device(id) ?: throw notFound(id)
        val end = to ?: (clock.instant() + CLOCK_ERROR)
        val start = from ?: (end - DEFAULT_PERIOD)
        if (start >= end) throw ResponseStatusException(BAD_REQUEST, "'from' must be before 'to'")
        return thin(store.history(id, start, end)).map { HistoryPoint(it.measuredAt, it.batteryMv, it.state) }
    }

    private fun thin(messages: List<Telemetry>): List<Telemetry> {
        val step = (messages.size + MOST_POINTS - 1) / MOST_POINTS
        return messages.filterIndexed { index, _ -> (messages.lastIndex - index) % step == 0 }
    }

    private fun needWater(place: Place) {
        if (!Lake.hasWaterAt(place)) throw ResponseStatusException(BAD_REQUEST, "There is no water there")
    }

    private fun notFound(id: String) = ResponseStatusException(NOT_FOUND, "No device $id")
}
