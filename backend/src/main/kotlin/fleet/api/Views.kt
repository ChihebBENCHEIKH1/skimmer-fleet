package fleet.api

import fleet.intake.Intake
import fleet.model.Alert
import fleet.model.AlertKind
import fleet.model.Device
import fleet.model.DeviceStatus
import fleet.model.Order
import fleet.model.PumpState
import fleet.queue.MessageQueue
import fleet.store.FleetStore
import org.springframework.stereotype.Component
import java.time.Clock
import java.time.Instant

/** [state] is null until the first message, and [order] is the newest one. */
data class DeviceView(
    val id: String,
    val name: String,
    val xMetres: Int,
    val yMetres: Int,
    val online: Boolean,
    val lastSeenAt: Instant?,
    val state: PumpState?,
    val levelMm: Int?,
    val currentMa: Int?,
    val batteryMv: Int?,
    val bagPercent: Int?,
    val trashPictures: Int?,
    val order: Order?,
    val alerts: List<AlertKind>,
)

/** [missing] messages were numbered by a device but never arrived. [refused] ones could not be read. */
data class NumbersView(
    val now: Instant,
    val listening: Boolean,
    val devices: Int,
    val online: Int,
    val waiting: Int,
    val saved: Long,
    val missing: Long,
    val refused: Int,
)

/** Builds what the outside sees. */
@Component
class Views(
    private val store: FleetStore,
    private val queue: MessageQueue,
    private val intake: Intake,
    private val clock: Clock,
) {
    fun devices(ids: Set<String>? = null, openAlerts: List<Alert> = store.openAlerts()): List<DeviceView> {
        val alerts = openAlerts.groupBy({ it.deviceId }, { it.kind })
        return store.devices()
            .filter { ids == null || it.id in ids }
            .map { view(it, store.status(it.id), alerts[it.id].orEmpty(), store.orders(it.id, most = 1).firstOrNull()) }
    }

    fun numbers(): NumbersView {
        val counts = store.counts()
        val devices = store.devices()
        return NumbersView(
            now = clock.instant(),
            listening = intake.listeningSince != null,
            devices = devices.size,
            online = devices.count { store.status(it.id).online },
            waiting = queue.waiting,
            saved = counts.saved,
            missing = counts.missing,
            refused = queue.refused,
        )
    }

    private fun view(device: Device, status: DeviceStatus, alerts: List<AlertKind>, order: Order?): DeviceView {
        val latest = status.latest
        val place = latest?.place ?: device.place
        return DeviceView(
            device.id, device.name, place.xMetres, place.yMetres, status.online, status.lastSeenAt,
            latest?.state, latest?.levelMm, latest?.currentMa, latest?.batteryMv, status.bagPercent,
            latest?.trashPictures, order, alerts,
        )
    }
}
