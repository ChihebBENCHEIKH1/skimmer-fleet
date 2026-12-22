package fleet.api

import fleet.FleetSettings
import fleet.SimulatorRunner
import fleet.intake.Intake
import fleet.store.FleetStore
import org.springframework.http.HttpStatus.ACCEPTED
import org.springframework.http.HttpStatus.NOT_FOUND
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.ResponseStatus
import org.springframework.web.bind.annotation.RestController
import org.springframework.web.server.ResponseStatusException

private const val CUT_SECONDS = 600L

@RestController
@RequestMapping("/api")
class SystemController(
    private val views: Views,
    private val store: FleetStore,
    private val intake: Intake,
    private val simulator: SimulatorRunner,
    private val settings: FleetSettings,
) {
    @GetMapping("/numbers")
    fun numbers(): NumbersView = views.numbers()

    /** For the demo: the device hears and says nothing for 10 minutes. */
    @PostMapping("/demo/cut/{id}")
    @ResponseStatus(ACCEPTED)
    fun cut(@PathVariable id: String) {
        store.device(id) ?: throw ResponseStatusException(NOT_FOUND, "No device $id")
        simulator.cut(id, CUT_SECONDS)
    }

    /** For the demo: the intake dies in the middle of its work and comes back a few seconds later. */
    @PostMapping("/demo/crash")
    @ResponseStatus(ACCEPTED)
    fun crash() {
        intake.crash()
        Thread.startVirtualThread {
            Thread.sleep(settings.crashLasts)
            intake.start()
        }
    }
}
