package fleet.queue

import java.time.Duration
import kotlin.test.Test
import kotlin.test.assertEquals

class InMemoryMessageQueueTest {
    private val queue = InMemoryMessageQueue()

    private fun publish(vararg bodies: String) = bodies.forEach { queue.publish(Message("t", it)) }

    private fun Consumer.takeAll() = take(100, Duration.ZERO)

    private fun List<Delivery>.bodies() = map { it.message.body }

    @Test
    fun `gives messages in order, and at most the number asked for`() {
        publish("a", "b", "c")
        val consumer = queue.connect()
        assertEquals(listOf("a", "b"), consumer.take(2, Duration.ZERO).bodies())
        assertEquals(listOf("c"), consumer.take(2, Duration.ZERO).bodies())
    }

    @Test
    fun `a message waits until it is confirmed`() {
        publish("a")
        val consumer = queue.connect()
        val delivery = consumer.takeAll().single()
        assertEquals(1, queue.waiting)
        consumer.confirm(delivery)
        assertEquals(0, queue.waiting)
    }

    @Test
    fun `a lost consumer gives its unconfirmed messages back in order`() {
        publish("a", "b", "c", "d")
        val lost = queue.connect()
        val taken = lost.take(3, Duration.ZERO)
        lost.confirm(taken[0])
        lost.close()

        val again = queue.connect().takeAll()
        assertEquals(listOf("b", "c", "d"), again.bodies())
        assertEquals(listOf(2, 2, 1), again.map { it.attempt })
    }

    @Test
    fun `a message that keeps failing is put aside after five attempts`() {
        publish("bad")
        val consumer = queue.connect()
        repeat(5) { attempt ->
            val delivery = consumer.takeAll().single()
            assertEquals(attempt + 1, delivery.attempt)
            consumer.retry(delivery)
        }
        assertEquals(emptyList(), consumer.takeAll())
        assertEquals(0, queue.waiting)
        assertEquals(1, queue.refused)
    }

    @Test
    fun `a waiting consumer wakes up when a message arrives`() {
        val consumer = queue.connect()
        Thread.ofVirtual().start {
            Thread.sleep(50)
            publish("late")
        }
        assertEquals(listOf("late"), consumer.take(10, Duration.ofSeconds(5)).bodies())
    }
}
