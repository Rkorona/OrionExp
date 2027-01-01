package io.orionexp.hook

import io.orionexp.BridgeSettings
import org.junit.Assert.assertEquals
import org.junit.Assert.fail
import org.junit.Test

class CatalogRedirectTest {
    private val official = "https://raw.githubusercontent.com/RookieEnough/Orion-Data/data/apps.json"
    private val target = BridgeSettings.DEFAULT_EXPANSION_URL

    private fun mirrors() = mutableListOf<Any?>(official, "m1", "m2", "m3")

    @Test
    fun replacesOnlyTheFirstMirrorAmongOtherFields() {
        val urls = mirrors()
        val other = listOf("config", "m1", "m2", "m3")
        assertEquals("applied", CatalogRedirect.redirect(target) { listOf("x", other, urls, null) })
        assertEquals(listOf<Any?>(target, "m1", "m2", "m3"), urls)
        assertEquals("config", other[0])
    }

    @Test
    fun resolvesCustomAndNodebugUrls() {
        val custom = "https://mirror.example.com/apps.json"
        assertEquals(custom, BridgeSettings.resolveUrl("  $custom  ", hideDebug = true))
        assertEquals(BridgeSettings.DEFAULT_NODEBUG_URL, BridgeSettings.resolveUrl("", hideDebug = true))
        assertEquals(target, BridgeSettings.resolveUrl("http://insecure", hideDebug = false))
        assertEquals(
            "skipped: invalid target url",
            CatalogRedirect.redirect("http://insecure.example/apps.json") { fail("must not search"); emptyList() },
        )
    }

    @Test
    fun resolvesSourceCombinations() {
        val base = "https://rkorona.github.io/OrionExp/apps"
        assertEquals("$base-izzy.json", BridgeSettings.resolveUrl("", false, izzy = true))
        assertEquals("$base-fdroid.json", BridgeSettings.resolveUrl("", false, fdroid = true))
        assertEquals("$base-lsposed.json", BridgeSettings.resolveUrl("", false, lsposed = true))
        assertEquals("$base-izzy-fdroid-nodebug.json", BridgeSettings.resolveUrl("", true, izzy = true, fdroid = true))
    }

    @Test
    fun missingOrAmbiguousListsAreLeftAlone() {
        val short = mutableListOf<Any?>(official)
        assertEquals("skipped: 0 matching lists", CatalogRedirect.redirect(target) { listOf(short) })
        val first = mirrors()
        val second = mirrors()
        assertEquals("skipped: 2 matching lists", CatalogRedirect.redirect(target) { listOf(first, second) })
        assertEquals(listOf<Any?>(official), short)
        assertEquals(official, first[0])
        assertEquals(official, second[0])
    }
}
