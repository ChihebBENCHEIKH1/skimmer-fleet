package fleet.api

import fleet.model.Alert
import fleet.store.FleetStore
import org.springframework.stereotype.Component
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.RestController
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter
import java.io.IOException
import java.util.concurrent.ConcurrentHashMap

private const val NO_TIMEOUT = 0L
private const val PAUSE_MS = 500L

data class LiveEvent(val devices: List<DeviceView>, val alerts: List<Alert>, val numbers: NumbersView)

/** Remembers for every open page which devices changed since its last event. */
@Component
class LiveUpdates {
    private val pages = ConcurrentHashMap.newKeySet<MutableSet<String>>()

    fun changed(deviceId: String) = pages.forEach { it += deviceId }

    fun open(devices: Collection<String>): MutableSet<String> {
        val changed = IdentitySet(devices)
        pages += changed
        return changed
    }

    fun close(page: MutableSet<String>) {
        pages -= page
    }

    /** Two pages with the same changes are still two pages, so sets are compared by identity. */
    private class IdentitySet(
        devices: Collection<String>,
        private val ids: MutableSet<String> = ConcurrentHashMap.newKeySet<String>().apply { addAll(devices) },
    ) : MutableSet<String> by ids {
        override fun equals(other: Any?) = this === other
        override fun hashCode() = System.identityHashCode(this)
    }
}

@RestController
class LiveController(private val updates: LiveUpdates, private val views: Views, private val store: FleetStore) {
    /** The first event has every device, the next ones only those that changed. */
    @GetMapping("/api/live")
    fun live(): SseEmitter {
        val emitter = SseEmitter(NO_TIMEOUT)
        Thread.startVirtualThread { send(emitter) }
        return emitter
    }

    /** One thread for each page, so a slow one only slows itself down. Its changes add up in the meantime. */
    private fun send(emitter: SseEmitter) {
        val changed = updates.open(store.devices().map { it.id })
        try {
            while (true) {
                val ids = changed.toSet()
                changed -= ids
                val alerts = store.openAlerts()
                emitter.send(LiveEvent(views.devices(ids, alerts), alerts, views.numbers()))
                Thread.sleep(PAUSE_MS)
            }
        } catch (_: IOException) {
            // The page was closed.
        } catch (_: IllegalStateException) {
            // The same, noticed by Spring first.
        } finally {
            updates.close(changed)
            emitter.complete()
        }
    }
}
