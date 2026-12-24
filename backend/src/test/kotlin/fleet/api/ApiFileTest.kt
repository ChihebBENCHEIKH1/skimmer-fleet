package fleet.api

import org.springframework.beans.factory.annotation.Autowired
import org.springframework.beans.factory.annotation.Qualifier
import org.springframework.beans.factory.config.YamlMapFactoryBean
import org.springframework.boot.test.context.SpringBootTest
import org.springframework.core.io.FileSystemResource
import org.springframework.test.context.ActiveProfiles
import org.springframework.web.servlet.mvc.method.annotation.RequestMappingHandlerMapping
import kotlin.test.Test
import kotlin.test.assertEquals

/** The security scan attacks the calls in `api.yaml`, so a call that is missing there is never attacked. */
@SpringBootTest
@ActiveProfiles("test")
class ApiFileTest(
    @param:Autowired @param:Qualifier("requestMappingHandlerMapping") private val server: RequestMappingHandlerMapping,
) {
    @Test
    fun `the file lists exactly the calls of the server`() {
        val offered = server.handlerMethods.filterValues { it.beanType.packageName.startsWith("fleet") }.keys
            .flatMap { call -> call.methodsCondition.methods.flatMap { method -> call.patternValues.map { "$method $it" } } }
        assertEquals(offered.sorted(), callsInFile().sorted())
    }

    private fun callsInFile(): List<String> {
        val file = YamlMapFactoryBean().apply { setResources(FileSystemResource("api.yaml")) }.getObject()!!
        val paths = file["paths"] as Map<*, *>
        return paths.flatMap { (path, about) ->
            (about as Map<*, *>).keys.filter { it != "parameters" }.map { "${it.toString().uppercase()} $path" }
        }
    }
}
