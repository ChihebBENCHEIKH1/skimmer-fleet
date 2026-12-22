package fleet.simulator

import fleet.model.Device
import fleet.queue.Message
import java.io.IOException
import java.io.Writer
import java.nio.file.Path
import java.time.Instant

/**
 * Runs the simulated devices from `simulator/fleet.c`. It stands in for the MQTT connection, in both directions.
 *
 * [devices] is asked once, when the program starts.
 * [speed] is simulated seconds per real second, 0 = as fast as possible.
 * [seconds] is how much time to simulate, 0 = until [stop].
 */
class Simulator(
    private val program: Path,
    private val devices: () -> List<Device>,
    private val start: Instant,
    private val speed: Int,
    private val seconds: Long = 0,
) {
    private val lock = Any()
    private var input: Writer? = null

    @Volatile
    private var process: Process? = null

    @Volatile
    private var stopped = false

    /** Returns when the program ends. */
    fun run(publish: (Message) -> Unit) {
        val command = listOf(program, start.toEpochMilli(), speed, seconds).map { "$it" }
        val running = ProcessBuilder(command).redirectError(ProcessBuilder.Redirect.INHERIT).start()
        process = running
        if (stopped) running.destroy()
        synchronized(lock) {
            input = running.outputWriter()
            devices().forEach(::switchOn)
            tell("begin")
        }
        running.inputReader().useLines { lines ->
            for (line in lines) publish(Message(line.substringBefore(' '), line.substringAfter(' ')))
        }
        val exit = running.waitFor()
        check(exit == 0 || stopped) { "The simulator ended with code $exit" }
    }

    fun switchOn(device: Device) = tell("add ${number(device.id)} ${device.place.xMetres} ${device.place.yMetres}")

    /** The device loses its connection for some simulated time. */
    fun cut(deviceId: String, seconds: Long) = tell("cut ${number(deviceId)} $seconds")

    fun send(message: Message) = tell("${message.topic} ${message.body}")

    fun stop() {
        stopped = true
        process?.destroy()
    }

    private fun number(deviceId: String) = deviceId.removePrefix("wc-").toInt()

    /** Like MQTT: nobody hears whether it arrived. */
    private fun tell(line: String) = synchronized(lock) {
        try {
            input?.apply { write("$line\n") }?.flush()
        } catch (_: IOException) {
            // The program has ended, and run() says so.
        }
    }
}
