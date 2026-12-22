package fleet.intake

import fleet.store.FleetStore
import java.time.Clock

/** Opens an alert for every device that has gone silent. Run it about once a second. */
class OfflineCheck(
    private val store: FleetStore,
    private val intake: Intake,
    private val clock: Clock,
    private val onChange: (deviceId: String) -> Unit = {},
) {
    fun run() {
        val listeningSince = intake.listeningSince ?: return
        val now = clock.instant()
        store.devices()
            .filter { device -> store.update(device.id) { onSilence(it, now, maxOf(listeningSince, device.addedAt)) } }
            .forEach { onChange(it.id) }
    }
}
