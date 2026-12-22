package fleet.intake

import fleet.queue.Consumer
import fleet.queue.Delivery
import fleet.queue.MessageQueue
import fleet.store.FleetStore
import io.micrometer.core.instrument.MeterRegistry
import org.slf4j.LoggerFactory
import java.time.Clock
import java.time.Duration
import java.time.Instant

private const val BATCH = 100
private val WAIT: Duration = Duration.ofMillis(200)
private const val FIRST_PAUSE_MS = 100L

/**
 * Takes messages from the queue, saves them and updates the alerts.
 * One worker keeps the messages of a device in order. With more, a newer message can be saved first, and the older one
 * then no longer opens or closes an alert.
 */
class Intake(
    private val queue: MessageQueue,
    private val store: FleetStore,
    private val clock: Clock,
    meters: MeterRegistry,
    private val workers: Int = 1,
    private val onChange: (deviceId: String) -> Unit = {},
) {
    private val log = LoggerFactory.getLogger(javaClass)
    private val reader = MessageReader(clock)
    private val saved = meters.counter("fleet.messages", "result", "saved")
    private val repeated = meters.counter("fleet.messages", "result", "repeated")
    private val refused = meters.counter("fleet.messages", "result", "refused")
    private val retried = meters.counter("fleet.messages", "result", "retried")

    private class Run(val since: Instant) {
        @Volatile
        var crashed = false
    }

    @Volatile
    private var run: Run? = null

    /** Null while the intake is down. */
    val listeningSince: Instant? get() = run?.since

    @Synchronized
    fun start() {
        if (run != null) return
        val started = Run(clock.instant())
        run = started
        repeat(workers) { Thread.ofPlatform().name("intake-${it + 1}").daemon().start { work(started) } }
    }

    /** Stops at once, like a killed server: what is in progress is not confirmed. */
    @Synchronized
    fun crash() {
        run?.crashed = true
        run = null
    }

    private fun work(run: Run) = queue.connect().use { consumer ->
        while (!run.crashed) {
            for (delivery in consumer.take(BATCH, WAIT)) {
                if (run.crashed) break
                handle(delivery, consumer, run)
            }
        }
    }

    private fun handle(delivery: Delivery, consumer: Consumer, run: Run) {
        try {
            val message = reader.read(delivery.message)
            if (store.device(message.deviceId) == null) throw RefusedMessage("Unknown device ${message.deviceId}")
            val isNew = store.save(message) { onMessage(it, message, clock.instant()) }
            (if (isNew) saved else repeated).increment()
            if (isNew) onChange(message.deviceId)
            // The worst moment to crash: saved, but the queue does not know it and will send it again.
            if (!run.crashed) consumer.confirm(delivery)
        } catch (e: RefusedMessage) {
            log.warn("Message refused: {}", e.message)
            refused.increment()
            consumer.refuse(delivery)
        } catch (e: RuntimeException) {
            log.warn("Message not saved, attempt {}: {}", delivery.attempt, e.toString())
            retried.increment()
            // Longer each time, so a short database problem does not use up all attempts.
            Thread.sleep(FIRST_PAUSE_MS shl delivery.attempt)
            consumer.retry(delivery)
        }
    }
}
