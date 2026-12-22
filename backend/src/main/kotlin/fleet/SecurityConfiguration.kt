package fleet

import jakarta.servlet.DispatcherType.ASYNC
import jakarta.servlet.DispatcherType.ERROR
import org.slf4j.LoggerFactory
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import org.springframework.http.HttpMethod.GET
import org.springframework.http.HttpStatus.UNAUTHORIZED
import org.springframework.security.config.annotation.web.builders.HttpSecurity
import org.springframework.security.config.annotation.web.invoke
import org.springframework.security.config.http.SessionCreationPolicy.STATELESS
import org.springframework.security.core.userdetails.User
import org.springframework.security.core.userdetails.UserDetailsService
import org.springframework.security.crypto.factory.PasswordEncoderFactories
import org.springframework.security.provisioning.InMemoryUserDetailsManager
import org.springframework.security.web.SecurityFilterChain
import org.springframework.security.web.authentication.HttpStatusEntryPoint
import org.springframework.security.web.util.matcher.DispatcherTypeRequestMatcher
import java.util.UUID

/** Everyone may look. Only the operator may change something. */
@Configuration
class SecurityConfiguration {
    @Bean
    fun security(http: HttpSecurity): SecurityFilterChain {
        http {
            authorizeHttpRequests {
                authorize(DispatcherTypeRequestMatcher(ASYNC), permitAll)
                authorize(DispatcherTypeRequestMatcher(ERROR), permitAll)
                val page = listOf("/", "/index.html", "/app.js", "/box.js", "/draw.js", "/style.css", "/icon.svg")
                for (path in page + "/api/**" + "/actuator/health") authorize(GET, path, permitAll)
                authorize(anyRequest, authenticated)
            }
            // No WWW-Authenticate header: the browser then never remembers the password by itself, so another
            // site cannot use it. That is also why no CSRF token is needed.
            httpBasic { authenticationEntryPoint = HttpStatusEntryPoint(UNAUTHORIZED) }
            csrf { disable() }
            sessionManagement { sessionCreationPolicy = STATELESS }
            headers { contentSecurityPolicy { policyDirectives = "default-src 'self'; frame-ancestors 'none'" } }
        }
        return http.build()
    }

    @Bean
    fun operator(settings: FleetSettings): UserDetailsService {
        val password = settings.operatorPassword.ifBlank {
            UUID.randomUUID().toString().also {
                LoggerFactory.getLogger(javaClass).info("Operator password for this run: {}", it)
            }
        }
        val encoded = PasswordEncoderFactories.createDelegatingPasswordEncoder().encode(password)
        return InMemoryUserDetailsManager(User.withUsername("operator").password(encoded).roles("OPERATOR").build())
    }
}
