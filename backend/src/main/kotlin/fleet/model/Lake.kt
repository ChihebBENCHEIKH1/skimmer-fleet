package fleet.model

import kotlin.math.hypot

/** Metres east and north of the middle of the lake. */
data class Place(val xMetres: Int, val yMetres: Int) {
    fun metresTo(other: Place): Double =
        hypot((xMetres - other.xMetres).toDouble(), (yMetres - other.yMetres).toDouble())
}

/** The imaginary round lake. The simulator has the same pier, in `simulator/device.h`. */
object Lake {
    const val RADIUS_METRES = 400
    val PIER = Place(0, -385)

    /** Straight lines between two places on a round lake never cross land. */
    fun hasWaterAt(place: Place): Boolean = place.metresTo(Place(0, 0)) <= RADIUS_METRES
}
