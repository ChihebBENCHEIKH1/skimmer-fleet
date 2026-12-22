package fleet.orders

import fleet.DEVICES
import fleet.START
import fleet.TestClock
import fleet.model.Place
import fleet.queue.Message
import fleet.seconds
import fleet.store.InMemoryFleetStore
import java.time.Duration
import kotlin.test.Test
import kotlin.test.assertEquals

class OrdersTest {
    private val store = InMemoryFleetStore(DEVICES, keep = Duration.ofDays(1))
    private val sent = ArrayList<Message>()
    private val changed = ArrayList<String>()
    private val orders = Orders(store, { sent += it }, TestClock()) { changed += it }

    @Test
    fun `stores an order and sends it in the words of the device`() {
        val go = orders.go("wc-0002", Place(120, -300), "operator")
        assertEquals(Place(120, -300) to START + seconds(120), go.goTo to go.expiresAt)
        assertEquals("operator", go.by)
        val stop = orders.stop("wc-0002", "operator")
        assertEquals(null, stop.goTo)

        val end = (START + seconds(120)).toEpochMilli()
        assertEquals(
            listOf(
                Message("devices/wc-0002/commands", "${go.number} $end GO 120 -300"),
                Message("devices/wc-0002/commands", "${stop.number} $end STOP"),
            ),
            sent,
        )
        assertEquals(listOf(stop, go), store.orders("wc-0002", 10))
        assertEquals(listOf("wc-0002", "wc-0002"), changed)
    }
}
