package io.orionexp.hook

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
        assertEquals("https://rkorona.github.io/OrionExp/apps.json", urls[0])
        assertEquals(listOf("m1", "m2", "m3"), urls.drop(1))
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
