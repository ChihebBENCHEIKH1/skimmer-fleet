package fleet

import org.springframework.security.authentication.AuthenticationManager
import org.springframework.security.authentication.BadCredentialsException
import org.springframework.security.core.Authentication
import org.springframework.security.core.AuthenticationException
import org.springframework.security.web.authentication.WebAuthenticationDetails
import java.time.Duration
import java.time.Instant
import java.time.InstantSource
import java.util.Collections
import java.util.concurrent.Semaphore

const val MOST_ADDRESSES = 10_000
private const val MOST_WRONG = 5
private val PAUSE: Duration = Duration.ofMinutes(1)

class TooManyWrongPasswords(val waitSeconds: Long) : AuthenticationException("Too many wrong passwords")

/**
 * Slows down guessing. After [MOST_WRONG] wrong passwords an address waits for one minute. Until then none of its
 * passwords is checked, not even the right one: every check costs processor time on purpose.
 */
class LoginLimit(private val passwords: AuthenticationManager, private val time: InstantSource) : AuthenticationManager {
    private class Address {
        /** Guesses that arrive together wait here, or all of them would be checked before the first one counts. */
        val checks = Semaphore(MOST_WRONG - 1)
        private var wrong = 0
        private var lastWrong = Instant.MIN

        @Synchronized
        fun waitUntil(now: Instant): Instant? {
            if (now >= lastWrong + PAUSE) wrong = 0
            return if (wrong >= MOST_WRONG) lastWrong + PAUSE else null
        }

        @Synchronized
        fun wrong(now: Instant) {
            wrong++
            lastWrong = now
        }

        @Synchronized
        fun right() {
            wrong = 0
        }
    }

    /** Forgets the oldest address when it is full, so guessing from many addresses cannot fill the memory. */
    private val known = Collections.synchronizedMap(object : LinkedHashMap<String, Address>() {
        override fun removeEldestEntry(eldest: Map.Entry<String, Address>) = size > MOST_ADDRESSES
    })

    val addresses: Int get() = known.size

    override fun authenticate(attempt: Authentication): Authentication {
        val from = (attempt.details as? WebAuthenticationDetails)?.remoteAddress ?: "unknown"
        val address = known.computeIfAbsent(from) { Address() }
        address.checks.acquire()
        try {
            val now = time.instant()
            address.waitUntil(now)?.let { throw TooManyWrongPasswords(Duration.between(now, it).plusMillis(999).toSeconds()) }
            return passwords.authenticate(attempt).also { address.right() }
        } catch (e: BadCredentialsException) {
            address.wrong(time.instant())
            throw e
        } finally {
            address.checks.release()
        }
    }
}
