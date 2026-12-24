package fleet

import jakarta.servlet.DispatcherType.ASYNC
import jakarta.servlet.DispatcherType.ERROR
import jakarta.servlet.http.HttpServletResponse
import org.slf4j.LoggerFactory
import org.springframework.context.annotation.Bean
import org.springframework.context.annotation.Configuration
import org.springframework.http.HttpHeaders.RETRY_AFTER
import org.springframework.http.HttpMethod.GET
import org.springframework.http.HttpStatus.TOO_MANY_REQUESTS
import org.springframework.http.HttpStatus.UNAUTHORIZED
import org.springframework.security.authentication.AuthenticationManager
import org.springframework.security.authentication.ProviderManager
import org.springframework.security.authentication.dao.DaoAuthenticationProvider
import org.springframework.security.config.annotation.web.builders.HttpSecurity
import org.springframework.security.config.annotation.web.invoke
import org.springframework.security.config.http.SessionCreationPolicy.STATELESS
import org.springframework.security.core.AuthenticationException
import org.springframework.security.core.userdetails.User
import org.springframework.security.crypto.factory.PasswordEncoderFactories
import org.springframework.security.provisioning.InMemoryUserDetailsManager
import org.springframework.security.web.AuthenticationEntryPoint
import org.springframework.security.web.SecurityFilterChain
import org.springframework.security.web.util.matcher.DispatcherTypeRequestMatcher
import java.time.InstantSource
import java.util.UUID

/** Everyone may look. Only the operator may change something. */
@Configuration
class SecurityConfiguration {
    @Bean
    fun security(http: HttpSecurity, logins: AuthenticationManager): SecurityFilterChain {
        http {
            authenticationManager = logins
            authorizeHttpRequests {
                authorize(DispatcherTypeRequestMatcher(ASYNC), permitAll)
                authorize(DispatcherTypeRequestMatcher(ERROR), permitAll)
                val page = listOf("/", "/index.html", "/app.js", "/box.js", "/draw.js", "/style.css", "/icon.svg")
                for (path in page + "/api/**" + "/actuator/health") authorize(GET, path, permitAll)
                authorize(anyRequest, authenticated)
            }
            // No WWW-Authenticate header: the browser then never remembers the password by itself, so another
            // site cannot use it. That is also why no CSRF token is needed.
            httpBasic { authenticationEntryPoint = AuthenticationEntryPoint { _, answer, problem -> refuse(answer, problem) } }
            csrf { disable() }
            sessionManagement { sessionCreationPolicy = STATELESS }
            headers {
                contentSecurityPolicy {
                    policyDirectives = "default-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
                }
            }
        }
        return http.build()
    }

    private fun refuse(answer: HttpServletResponse, problem: AuthenticationException) {
        if (problem is TooManyWrongPasswords) {
            answer.setHeader(RETRY_AFTER, "${problem.waitSeconds}")
            answer.status = TOO_MANY_REQUESTS.value()
        } else {
            answer.status = UNAUTHORIZED.value()
        }
    }

    @Bean
    fun logins(settings: FleetSettings): AuthenticationManager {
        val password = settings.operatorPassword.ifBlank {
            UUID.randomUUID().toString().also {
                LoggerFactory.getLogger(javaClass).info("Operator password for this run: {}", it)
            }
        }
        val encoded = PasswordEncoderFactories.createDelegatingPasswordEncoder().encode(password)
        val operator = InMemoryUserDetailsManager(User.withUsername("operator").password(encoded).roles("OPERATOR").build())
        // Real time. The clock of the lake runs 60 times faster, so a minute would be over after a second.
        return LoginLimit(ProviderManager(DaoAuthenticationProvider(operator)), InstantSource.system())
    }
}
