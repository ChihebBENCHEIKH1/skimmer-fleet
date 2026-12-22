package fleet

import org.springframework.boot.context.properties.ConfigurationProperties
import java.time.Duration

/** The `fleet` part of `application.yml`. An empty [simulator] means no simulated devices. */
@ConfigurationProperties("fleet")
data class FleetSettings(
    val devices: Int,
    val speed: Int,
    val simulator: String,
    val operatorPassword: String,
    val keepHistory: Duration,
    val crashLasts: Duration,
)
