package fleet.queue

import java.time.Duration
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

private const val MOST_ATTEMPTS = 5

/** Stands in for RabbitMQ. The messages are lost when the program ends. */
class InMemoryMessageQueue : MessageQueue {
    private val lock = ReentrantLock()
    private val arrived = lock.newCondition()
    private val ready = ArrayDeque<Delivery>()
    private var taken = 0
    private var putAside = 0

    override val waiting: Int get() = lock.withLock { ready.size + taken }
    override val refused: Int get() = lock.withLock { putAside }

    override fun publish(message: Message) = lock.withLock {
        ready.addLast(Delivery(message, attempt = 1))
        arrived.signal()
    }

    override fun connect(): Consumer = Connection()

    private inner class Connection : Consumer {
        private val unconfirmed = LinkedHashSet<Delivery>()

        override fun take(most: Int, wait: Duration): List<Delivery> = lock.withLock {
            var left = wait.toNanos()
            while (ready.isEmpty() && left > 0) left = arrived.awaitNanos(left)
            val batch = List(minOf(most, ready.size)) { ready.removeFirst() }
            unconfirmed += batch
            taken += batch.size
            batch
        }

        override fun confirm(delivery: Delivery) = lock.withLock { release(delivery) }

        override fun retry(delivery: Delivery) = lock.withLock {
            release(delivery)
            nextAttempt(delivery)?.let(ready::addLast)
            arrived.signal()
        }

        override fun refuse(delivery: Delivery) = lock.withLock {
            release(delivery)
            putAside += 1
        }

        override fun close() = lock.withLock {
            unconfirmed.reversed().forEach { delivery ->
                taken--
                nextAttempt(delivery)?.let(ready::addFirst)
            }
            unconfirmed.clear()
            arrived.signalAll()
        }

        private fun release(delivery: Delivery) {
            check(unconfirmed.remove(delivery)) { "This consumer does not hold that message" }
            taken--
        }

        private fun nextAttempt(delivery: Delivery): Delivery? {
            if (delivery.attempt < MOST_ATTEMPTS) return Delivery(delivery.message, delivery.attempt + 1)
            putAside++
            return null
        }
    }
}
