package fleet

import fleet.api.LiveUpdates
import fleet.intake.Intake
import fleet.intake.OfflineCheck
import fleet.model.Device
import fleet.orders.Orders
import fleet.queue.DeviceLink
import fleet.queue.InMemoryMessageQueue
import fleet.queue.Message
import fleet.queue.MessageQueue
import fleet.simulator.FastClock
import fleet.simulator.Simulator
import fleet.simulator.demoFleet
import fleet.store.FleetStore
import fleet.store.InMemoryFleetStore
import io.micrometer.core.instrument.MeterRegistry
import org.slf4j.LoggerFactory
import org.springframework.boot.ApplicationArguments
import org.springframework.boot.ApplicationRunner
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import org.springframework.scheduling.annotation.Scheduled
import org.springframework.stereotype.Component
import java.nio.file.Path
import java.time.Clock
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneOffset

/** To use RabbitMQ and PostgreSQL, write the two classes and change [queue] and [store] here. */
@Configuration
class FleetConfiguration(private val settings: FleetSettings) {
    /** The simulated day starts in the morning: at night the devices only wait. */
    @Bean
    fun clock(): Clock =
        FastClock(LocalDate.now(ZoneOffset.UTC).atTime(LocalTime.of(8, 0)).toInstant(ZoneOffset.UTC), settings.speed)

    @Bean
    fun queue(): MessageQueue = InMemoryMessageQueue()

    @Bean
    fun store(): FleetStore = InMemoryFleetStore(demoFleet(settings.devices), settings.keepHistory)

    @Bean(initMethod = "start", destroyMethod = "crash")
    fun intake(queue: MessageQueue, store: FleetStore, clock: Clock, meters: MeterRegistry, live: LiveUpdates) =
        Intake(queue, store, clock, meters, onChange = live::changed)

    @Bean
    fun offlineCheck(store: FleetStore, intake: Intake, clock: Clock, live: LiveUpdates) =
        OfflineCheck(store, intake, clock, live::changed)

    @Bean
    fun orders(store: FleetStore, link: DeviceLink, clock: Clock, live: LiveUpdates) =
        Orders(store, link, clock, onChange = live::changed)
}

@Component
class OfflineTimer(private val check: OfflineCheck) {
    @Scheduled(fixedDelay = 1000)
    fun run() = check.run()
}

/** Starts the simulated devices once the server is ready, and stops them with it. */
@Component
class SimulatorRunner(
    private val settings: FleetSettings,
    private val queue: MessageQueue,
    private val store: FleetStore,
    private val clock: Clock,
) : ApplicationRunner, AutoCloseable, DeviceLink {
    @Volatile
    private var simulator: Simulator? = null

    override fun run(args: ApplicationArguments) {
        if (settings.simulator.isBlank()) return
        val started = Simulator(Path.of(settings.simulator), store::devices, clock.instant(), settings.speed)
        simulator = started
        Thread.ofPlatform().name("simulator").daemon().start {
            try {
                started.run(queue::publish)
            } catch (e: Exception) {
                LoggerFactory.getLogger(javaClass).error("The simulated devices stopped", e)
            }
        }
    }

    override fun send(message: Message) {
        simulator?.send(message)
    }

    fun switchOn(device: Device) {
        simulator?.switchOn(device)
    }

    fun cut(deviceId: String, seconds: Long) {
        simulator?.cut(deviceId, seconds)
    }

    override fun close() {
        simulator?.stop()
    }
}
