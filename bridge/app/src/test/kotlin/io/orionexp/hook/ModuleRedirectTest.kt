package io.orionexp.hook

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ModuleRedirectTest {
    private val official = "https://magisk-modules-alt-repo.github.io/json-v2/json/modules.json"

    @Test
    fun puts_target_first_and_keeps_official_as_fallback() {
        assertEquals(listOf("https://x/m.json", official), ModuleRedirect.rewrite(listOf(official), "https://x/m.json"))
    }

    @Test
    fun leaves_other_requests_alone() {
        assertNull(ModuleRedirect.rewrite(listOf("https://other"), "https://x/m.json"))
        assertNull(ModuleRedirect.rewrite(null, "https://x/m.json"))
    }
}
