package fleet.queue

import java.time.Duration

data class Message(val topic: String, val body: String)

/** One handing-over of a message. [attempt] is 1 the first time. */
class Delivery(val message: Message, val attempt: Int)

/**
 * A durable queue, with the rules of RabbitMQ: a message leaves it only once a consumer has confirmed it.
 */
interface MessageQueue {
    fun publish(message: Message)

    fun connect(): Consumer

    /** Messages not confirmed yet, including those a consumer is working on. */
    val waiting: Int

    /** Messages put aside because nobody could handle them. */
    val refused: Int
}

/** One connection to the queue. Closing it gives back everything it had not confirmed. */
interface Consumer : AutoCloseable {
    fun take(most: Int, wait: Duration): List<Delivery>

    fun confirm(delivery: Delivery)

    /** Tries again later. After too many attempts the message is put aside. */
    fun retry(delivery: Delivery)

    fun refuse(delivery: Delivery)

    override fun close()
}
