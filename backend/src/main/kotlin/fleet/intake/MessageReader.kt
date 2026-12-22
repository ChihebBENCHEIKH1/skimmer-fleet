package fleet.intake

import com.fasterxml.jackson.annotation.JsonProperty
import fleet.model.OrderReport
import fleet.model.OrderState
import fleet.model.Place
import fleet.model.PumpState
import fleet.model.Telemetry
import fleet.queue.Message
import tools.jackson.core.JacksonException
import tools.jackson.module.kotlin.jacksonObjectMapper
import tools.jackson.module.kotlin.readValue
import java.time.Clock
import java.time.Duration
import java.time.Instant

/** The message is wrong, so trying again would not help. */
class RefusedMessage(reason: String, cause: Throwable? = null) : Exception(reason, cause)

private val TOPIC = Regex("devices/([^/]+)/telemetry")
/** How far the clock of a device may be ahead. */
val CLOCK_ERROR: Duration = Duration.ofMinutes(5)

class MessageReader(private val clock: Clock) {
    private val json = jacksonObjectMapper()

    fun read(message: Message): Telemetry {
        val (deviceId) = TOPIC.matchEntire(message.topic)?.destructured
            ?: throw RefusedMessage("Unknown topic ${message.topic}")
        val body = try {
            json.readValue<Body>(message.body)
        } catch (e: JacksonException) {
            throw RefusedMessage("Unreadable message from $deviceId", e)
        }
        val measuredAt = Instant.ofEpochMilli(body.measuredAt)
        if (body.boot.isBlank() || body.seq < 1) throw RefusedMessage("Message without a number from $deviceId")
        // It would stay the newest message, and hide every real one.
        if (measuredAt > clock.instant() + CLOCK_ERROR) throw RefusedMessage("Message from the future from $deviceId")
        return Telemetry(
            deviceId, body.boot, body.seq, measuredAt, body.state,
            body.levelMm, body.currentMa, body.batteryMv, body.trashPictures,
            Place(body.xMetres, body.yMetres), order(body, measuredAt, deviceId),
        )
    }

    private fun order(body: Body, at: Instant, deviceId: String): OrderReport? {
        if (body.order == 0L) return null
        val state = OrderState.entries.find { it.saidByDevice && it.name == body.orderResult }
            ?: throw RefusedMessage("Unknown order result ${body.orderResult} from $deviceId")
        return OrderReport(body.order, state, at)
    }

    /** [order] is 0 as long as the device has never had one. */
    private data class Body(
        val boot: String,
        val seq: Long,
        @JsonProperty("measured_at") val measuredAt: Long,
        val state: PumpState,
        @JsonProperty("level_mm") val levelMm: Int,
        @JsonProperty("current_ma") val currentMa: Int,
        @JsonProperty("battery_mv") val batteryMv: Int,
        @JsonProperty("trash_pictures") val trashPictures: Int,
        @JsonProperty("x_m") val xMetres: Int,
        @JsonProperty("y_m") val yMetres: Int,
        val order: Long,
        @JsonProperty("order_result") val orderResult: String,
    )
}
