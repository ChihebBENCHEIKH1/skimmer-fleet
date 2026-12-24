package fleet.api

import org.apache.tomcat.util.http.InvalidParameterException
import org.springframework.http.HttpStatus.BAD_REQUEST
import org.springframework.http.ProblemDetail
import org.springframework.web.bind.annotation.ExceptionHandler
import org.springframework.web.bind.annotation.RestControllerAdvice

/** Without this, `/api/alerts?=` counts as a failure of the server and puts a long error into the log. */
@RestControllerAdvice
class UnreadableAddress {
    @ExceptionHandler(InvalidParameterException::class)
    fun refuse() = ProblemDetail.forStatusAndDetail(BAD_REQUEST, "The part after '?' cannot be read")
}
