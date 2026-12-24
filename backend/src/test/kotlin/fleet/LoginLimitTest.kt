package fleet

import org.springframework.security.authentication.AuthenticationManager
import org.springframework.security.authentication.BadCredentialsException
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken
import org.springframework.security.web.authentication.WebAuthenticationDetails
import java.time.Instant
import java.time.InstantSource
import java.util.concurrent.Callable
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicInteger
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

class LoginLimitTest {
    private var now = Instant.parse("2026-12-24T12:00:00Z")
    private var checkLasts = 0L
    private val checked = AtomicInteger()

    private val passwords = AuthenticationManager {
        checked.incrementAndGet()
        Thread.sleep(checkLasts)
        if (it.credentials != "right") throw BadCredentialsException("wrong")
        it
    }
    private val limit = LoginLimit(passwords, InstantSource { now })

    private fun tryPassword(password: String, address: String = "10.0.0.1") {
        val attempt = UsernamePasswordAuthenticationToken.unauthenticated("operator", password)
        attempt.details = WebAuthenticationDetails(address, null)
        limit.authenticate(attempt)
    }

    private fun guess(times: Int, address: String = "10.0.0.1") =
        repeat(times) { assertFailsWith<BadCredentialsException> { tryPassword("guess $it", address) } }

    @Test
    fun `after 5 wrong passwords not even the right one is checked`() {
        guess(5)
        val refused = assertFailsWith<TooManyWrongPasswords> { tryPassword("right") }
        assertEquals(60, refused.waitSeconds)
        assertEquals(5, checked.get(), "a refused attempt must not cost a password check")
    }

    @Test
    fun `the wait ends after a minute, also when somebody keeps trying`() {
        guess(5)
        now += seconds(59)
        assertEquals(1, assertFailsWith<TooManyWrongPasswords> { tryPassword("right") }.waitSeconds)
        now += seconds(1)
        tryPassword("right")
    }

    @Test
    fun `another address is not affected`() {
        guess(5)
        tryPassword("right", address = "10.0.0.2")
    }

    @Test
    fun `the right password starts the count again`() {
        guess(4)
        tryPassword("right")
        guess(4)
        tryPassword("right")
    }

    @Test
    fun `many guesses at the same moment do not get around it`() {
        checkLasts = 20
        val outcomes = Executors.newVirtualThreadPerTaskExecutor().use { threads ->
            threads.invokeAll(List(200) { Callable { runCatching { tryPassword("guess $it") }.exceptionOrNull() } }).map { it.get() }
        }
        assertEquals(200, outcomes.count { it is BadCredentialsException || it is TooManyWrongPasswords })
        assertTrue(checked.get() in 5..8, "${checked.get()} passwords were checked")
    }

    @Test
    fun `remembers a limited number of addresses`() {
        repeat(MOST_ADDRESSES + 50) { guess(1, address = "address $it") }
        assertEquals(MOST_ADDRESSES, limit.addresses)
    }
}
