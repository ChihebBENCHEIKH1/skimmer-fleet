package fleet.simulator

import fleet.model.Device
import fleet.model.Lake
import fleet.model.Place
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.math.sqrt

private val GOLDEN_ANGLE = PI * (3 - sqrt(5.0))

/** Devices spread evenly over an imaginary round lake, like the seeds of a sunflower. */
fun demoFleet(count: Int): List<Device> = List(count) { index ->
    val distance = Lake.RADIUS_METRES * sqrt((index + 0.5) / count)
    val angle = index * GOLDEN_ANGLE
    Device(
        id = "wc-%04d".format(index + 1),
        name = "Box ${index + 1}",
        place = Place((distance * cos(angle)).roundToInt(), (distance * sin(angle)).roundToInt()),
    )
}
