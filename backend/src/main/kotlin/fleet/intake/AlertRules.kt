package fleet.intake

import fleet.model.AlertKind
import fleet.model.DeviceStatus
import fleet.model.Telemetry
import fleet.store.Changes
import java.time.Duration
import java.time.Instant

/** Three regular messages missed in a row. */
val SILENCE_LIMIT: Duration = Duration.ofSeconds(90)

private val PROBLEMS = AlertKind.entries - AlertKind.OFFLINE

/**
 * A problem starts and ends when the device measured it. A connection comes back when the server hears the device:
 * after an outage the first messages are old ones, from before the alert was opened.
 */
fun onMessage(status: DeviceStatus, message: Telemetry, now: Instant): Changes {
    val latest = status.latest
    val connected = mapOf(AlertKind.OFFLINE to now)
    if (latest != null && message.measuredAt <= latest.measuredAt) {
        // An old message says nothing about the device today, except that it is connected.
        return Changes(status.copy(lastSeenAt = now, online = true), close = connected)
    }
    val problem = setOfNotNull(message.state.alert)
    return Changes(
        DeviceStatus(message, now, bagPercent = bagPercent(status, message)),
        open = problem.associateWith { message.measuredAt },
        close = (PROBLEMS - problem).associateWith { message.measuredAt } + connected,
        order = message.order,
    )
}

/** Null when there is nothing new to say. Before [listeningSince] the server could not hear this device. */
fun onSilence(status: DeviceStatus, now: Instant, listeningSince: Instant): Changes? {
    val silentSince = maxOf(status.lastSeenAt ?: listeningSince, listeningSince)
    if (!status.online || now < silentSince + SILENCE_LIMIT) return null
    return Changes(status.copy(online = false), open = mapOf(AlertKind.OFFLINE to now))
}
