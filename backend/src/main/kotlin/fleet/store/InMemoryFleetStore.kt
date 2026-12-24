package fleet.store

import fleet.model.Alert
import fleet.model.AlertKind
import fleet.model.Device
import fleet.model.DeviceStatus
import fleet.model.Order
import fleet.model.OrderReport
import fleet.model.OrderState
import fleet.model.Place
import fleet.model.Telemetry
import java.time.Duration
import java.time.Instant
import java.util.TreeMap
import java.util.concurrent.ConcurrentSkipListMap
import java.util.concurrent.atomic.AtomicLong

private val OPEN = setOf(OrderState.SENT, OrderState.MOVING)

/** Stands in for PostgreSQL. It keeps the history for [keep] and loses everything when the program ends. */
class InMemoryFleetStore(devices: List<Device>, private val keep: Duration) : FleetStore {
    private val rows = devices.associateTo(ConcurrentSkipListMap()) { it.id to Row(it) }
    private val alerts = ConcurrentSkipListMap<Long, Alert>()
    private val lastAlertId = AtomicLong()
    private val lastOrderNumber = AtomicLong()

    override fun devices(): List<Device> = rows.values.map { it.device }

    override fun device(id: String): Device? = rows[id]?.device

    override fun save(message: Telemetry, decide: (DeviceStatus) -> Changes): Boolean = locked(message.deviceId) {
        val key = Key(message.measuredAt, message.boot, message.seq)
        if (key in history || isTooOld(message)) return@locked false
        carryOut(decide(status))
        history[key] = message
        history.headMap(Key(history.lastKey().measuredAt - keep)).clear()
        numbers.getOrPut(message.boot) { Numbers() }.add(message.seq)
        true
    }

    override fun update(deviceId: String, decide: (DeviceStatus) -> Changes?): Boolean = locked(deviceId) {
        decide(status)?.let { carryOut(it) } != null
    }

    override fun status(deviceId: String): DeviceStatus = locked(deviceId) { status }

    override fun history(deviceId: String, from: Instant, to: Instant): List<Telemetry> = locked(deviceId) {
        if (from < to) history.subMap(Key(from), Key(to)).values.toList() else emptyList()
    }

    override fun openAlerts(): List<Alert> = alerts.values.filter { it.closedAt == null }

    override fun latestAlerts(most: Int): List<Alert> = alerts.descendingMap().values.take(most)

    override fun acceptAlert(id: Long, at: Instant): Alert? = alerts.computeIfPresent(id) { _, alert ->
        if (alert.acceptedAt == null && alert.closedAt == null) alert.copy(acceptedAt = at) else alert
    }

    override fun counts(): MessageCounts {
        val numbers = rows.keys.flatMap { id -> locked(id) { numbers.values.map { it.copy() } } }
        return MessageCounts(saved = numbers.sumOf { it.count }, missing = numbers.sumOf { it.highest - it.count })
    }

    @Synchronized
    override fun addDevice(place: Place, at: Instant): Device {
        val number = rows.size + 1
        val device = Device("wc-%04d".format(number), "Box $number", place, at)
        rows[device.id] = Row(device)
        return device
    }

    override fun addOrder(deviceId: String, goTo: Place?, by: String, at: Instant, expiresAt: Instant): Order =
        locked(deviceId) {
            Order(lastOrderNumber.incrementAndGet(), deviceId, goTo, by, at, expiresAt).also { orders[it.number] = it }
        }

    override fun orders(deviceId: String, most: Int): List<Order> = locked(deviceId) {
        orders.descendingMap().values.take(most)
    }

    private fun <T> locked(deviceId: String, work: Row.() -> T): T {
        val row = requireNotNull(rows[deviceId]) { "Unknown device $deviceId" }
        return synchronized(row) { row.work() }
    }

    private fun Row.isTooOld(message: Telemetry) =
        history.isNotEmpty() && message.measuredAt < history.lastKey().measuredAt - keep

    private fun Row.carryOut(changes: Changes) {
        status = changes.status
        changes.close.forEach { (kind, at) ->
            openAlerts.remove(kind)?.let { id -> alerts.computeIfPresent(id) { _, it -> it.copy(closedAt = at) } }
        }
        changes.open.forEach { (kind, at) ->
            if (kind !in openAlerts) {
                val alert = Alert(lastAlertId.incrementAndGet(), device.id, kind, openedAt = at)
                alerts[alert.id] = alert
                openAlerts[kind] = alert.id
            }
        }
        changes.order?.let { settle(it) }
    }

    /** The device repeats its report in every message, so mostly there is nothing new. */
    private fun Row.settle(report: OrderReport) {
        orders.computeIfPresent(report.number) { _, order ->
            if (order.state == report.state) order else order.copy(state = report.state, stateSince = report.at)
        }
        orders.headMap(report.number).replaceAll { _, order ->
            if (order.state in OPEN) order.copy(state = OrderState.REPLACED, stateSince = report.at) else order
        }
    }

    private class Row(val device: Device) {
        var status = DeviceStatus()
        val history = TreeMap<Key, Telemetry>()
        val openAlerts = HashMap<AlertKind, Long>()
        val orders = TreeMap<Long, Order>()
        val numbers = HashMap<String, Numbers>()
    }

    /** What makes a message unique. The time comes first, so the history is sorted by it. */
    private data class Key(val measuredAt: Instant, val boot: String = "", val seq: Long = 0) : Comparable<Key> {
        override fun compareTo(other: Key) = compareValuesBy(this, other, Key::measuredAt, Key::boot, Key::seq)
    }

    /** The messages of one start of a device: the highest number seen, and how many arrived. */
    private data class Numbers(var highest: Long = 0, var count: Long = 0) {
        fun add(seq: Long) {
            highest = maxOf(highest, seq)
            count++
        }
    }
}
