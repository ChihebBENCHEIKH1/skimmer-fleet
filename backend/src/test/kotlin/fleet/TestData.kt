package fleet

import fleet.model.Device
import fleet.model.OrderReport
import fleet.model.OrderState
import fleet.model.Place
import fleet.model.PumpState
import fleet.model.Telemetry
import fleet.queue.Message
import java.time.Clock
import java.time.Duration
import java.time.Instant
import java.time.ZoneId
import java.time.ZoneOffset

val START: Instant = Instant.parse("2026-12-23T08:00:00Z")

val DEVICES = listOf(Device("wc-0001", "Box 1", Place(0, 0)), Device("wc-0002", "Box 2", Place(50, -20)))

fun seconds(count: Long): Duration = Duration.ofSeconds(count)

fun telemetry(
    seq: Long,
    state: PumpState = PumpState.WAITING,
    deviceId: String = "wc-0001",
    boot: String = "a1b2",
    measuredAt: Instant = START + seconds(30 * seq),
    levelMm: Int = 510,
    place: Place = Place(0, 0),
    order: Pair<Long, OrderState>? = null,
) = Telemetry(
    deviceId, boot, seq, measuredAt, state, levelMm, currentMa = 0, batteryMv = 13200, trashPictures = 0,
    place, order?.let { (number, result) -> OrderReport(number, result, measuredAt) },
)

fun Telemetry.toMessage() = Message(
    "devices/$deviceId/telemetry",
    """{"boot":"$boot","seq":$seq,"measured_at":${measuredAt.toEpochMilli()},"state":"$state",""" +
        """"level_mm":$levelMm,"current_ma":$currentMa,"battery_mv":$batteryMv,"trash_pictures":$trashPictures,""" +
        """"x_m":${place.xMetres},"y_m":${place.yMetres},"order":${order?.number ?: 0},"order_result":"${order?.state ?: "NONE"}"}""",
)

class TestClock(@Volatile var now: Instant = START) : Clock() {
    override fun instant(): Instant = now
    override fun getZone(): ZoneId = ZoneOffset.UTC
    override fun withZone(zone: ZoneId): Clock = this
}
