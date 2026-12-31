package io.orionexp.hook

import io.orionexp.BridgeSettings
import org.junit.Assert.assertEquals
import org.junit.Assert.fail
import org.junit.Test

class CatalogRedirectTest {
    private val official = "https://raw.githubusercontent.com/RookieEnough/Orion-Data/data/apps.json"

    private fun mirrors() = mutableListOf<Any?>(official, "m1", "m2", "m3")

    @Test
    fun replacesOnlyTheFirstMirror() {
        val urls = mirrors()
        assertEquals("applied", CatalogRedirect.redirect(60) { urls })
        assertEquals(BridgeSettings.DEFAULT_EXPANSION_URL, urls[0])
        assertEquals(listOf("m1", "m2", "m3"), urls.drop(1))
    }

    @Test
    fun supportsCustomAndNodebugUrls() {
        val custom = "https://mirror.example.com/apps.json"
        assertEquals(custom, BridgeSettings.resolveUrl("  $custom  ", hideDebug = true))
        assertEquals(BridgeSettings.DEFAULT_NODEBUG_URL, BridgeSettings.resolveUrl("", hideDebug = true))
        assertEquals(BridgeSettings.DEFAULT_EXPANSION_URL, BridgeSettings.resolveUrl("http://insecure", hideDebug = false))

        val urls = mirrors()
        assertEquals("applied", CatalogRedirect.redirect(60, custom) { urls })
        assertEquals(custom, urls[0])

        assertEquals(
            "skipped: invalid target url",
            CatalogRedirect.redirect(60, "http://insecure.example/apps.json") { fail("must not be read") },
        )
    }

    @Test
    fun unsupportedVersionNeverReadsTheList() {
        assertEquals(
            "skipped: unsupported versionCode 61",
            CatalogRedirect.redirect(61) { fail("must not be read") },
        )
    }

    @Test
    fun unexpectedContentIsLeftAlone() {
        val short = mutableListOf<Any?>(official)
        val moved = mutableListOf<Any?>("other", "m1", "m2", "m3")
        assertEquals("skipped: unexpected list content", CatalogRedirect.redirect(60) { short })
        assertEquals("skipped: unexpected list content", CatalogRedirect.redirect(60) { moved })
        assertEquals("skipped: field is not a list", CatalogRedirect.redirect(60) { "x" })
        assertEquals(listOf<Any?>(official), short)
        assertEquals("other", moved[0])
    }
}
