package fleet.intake

import fleet.START
import fleet.TestClock
import fleet.model.OrderState
import fleet.model.Place
import fleet.model.PumpState
import fleet.queue.Message
import fleet.seconds
import fleet.telemetry
import fleet.toMessage
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith

class MessageReaderTest {
    private val reader = MessageReader(TestClock(START))
    private val good = telemetry(1, PumpState.BAG_FULL, measuredAt = START, place = Place(120, -300), order = 5L to OrderState.ARRIVED)

    @Test
    fun `reads a message from a device`() = assertEquals(good, reader.read(good.toMessage()))

    @Test
    fun `reads that there is no order yet`() {
        val none = good.copy(order = null)
        assertEquals(none, reader.read(none.toMessage()))
    }

    @Test
    fun `refuses what it cannot trust`() {
        val body = good.toMessage().body
        val wrong = listOf(
            Message("devices/wc-0001/telemetry", "not json"),
            Message("devices/wc-0001/telemetry", "{}"),
            Message("devices/wc-0001/telemetry", body.replace("BAG_FULL", "DANCING")),
            Message("devices/wc-0001/telemetry", body.replace("\"battery_mv\":13200,", "")),
            Message("devices/wc-0001/telemetry", body.replace("\"seq\":1,", "\"seq\":0,")),
            Message("devices/wc-0001/telemetry", body.replace("a1b2", "")),
            Message("devices/wc-0001/telemetry", body.replace("\"x_m\":120,", "")),
            Message("devices/wc-0001/telemetry", body.replace("ARRIVED", "LOST")),
            Message("devices/wc-0001/telemetry", body.replace("ARRIVED", "SENT")),   // only the server says that
            Message("devices/wc-0001", body),
            Message("devices/a/b/telemetry", body),
        )
        for (message in wrong) assertFailsWith<RefusedMessage>("$message") { reader.read(message) }
    }

    @Test
    fun `refuses a time in the future, which would hide every later message`() {
        reader.read(good.copy(measuredAt = START + seconds(300)).toMessage())
        assertFailsWith<RefusedMessage> { reader.read(good.copy(measuredAt = START + seconds(301)).toMessage()) }
    }
}
