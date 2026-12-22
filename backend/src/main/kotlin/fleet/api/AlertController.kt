package fleet.api

import fleet.model.Alert
import fleet.store.FleetStore
import org.springframework.http.HttpStatus.CONFLICT
import org.springframework.http.HttpStatus.NOT_FOUND
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RequestParam
import org.springframework.web.bind.annotation.RestController
import org.springframework.web.server.ResponseStatusException
import java.time.Clock

private const val MOST_ALERTS = 200

@RestController
@RequestMapping("/api/alerts")
class AlertController(private val store: FleetStore, private val clock: Clock) {
    @GetMapping
    fun all(@RequestParam(defaultValue = "false") open: Boolean): List<Alert> =
        if (open) store.openAlerts() else store.latestAlerts(MOST_ALERTS)

    /** The operator says "I am on it". Saying it twice changes nothing. */
    @PostMapping("/{id}/accept")
    fun accept(@PathVariable id: Long): Alert {
        val alert = store.acceptAlert(id, clock.instant()) ?: throw ResponseStatusException(NOT_FOUND, "No alert $id")
        if (alert.closedAt != null) throw ResponseStatusException(CONFLICT, "Alert $id is already closed")
        return alert
    }
}
