package io.orionexp.hook

import io.orionexp.BridgeSettings
import java.lang.reflect.Modifier
import org.luckypray.dexkit.DexKitBridge

/**
 * Points Orion's first apps.json mirror at the expansion catalog.
 *
 * R8 renames classes and fields on every build, so the mirror list is located by its content:
 * DexKit finds classes using the official URL, then a static four-item list starting with it.
 */
internal object CatalogRedirect {
    private const val OFFICIAL =
        "https://raw.githubusercontent.com/RookieEnough/Orion-Data/data/apps.json"

    /** Returns a short status for the log. Changes nothing unless exactly one list matches. */
    fun apply(
        classLoader: ClassLoader,
        apkPath: String,
        targetUrl: String = BridgeSettings.DEFAULT_EXPANSION_URL,
    ): String =
        redirect(targetUrl) {
            System.loadLibrary("dexkit")
            val names = DexKitBridge.create(apkPath).use { bridge ->
                bridge.findClass { matcher { usingStrings(OFFICIAL) } }.map { it.name }
            }
            names.flatMap { staticValues(Class.forName(it, true, classLoader)) }
        }

    private fun staticValues(type: Class<*>): List<Any?> =
        type.declaredFields.filter { Modifier.isStatic(it.modifiers) }.map {
            it.isAccessible = true
            it.get(null)
        }

    fun redirect(targetUrl: String, candidates: () -> List<Any?>): String {
        if (!targetUrl.startsWith("https://")) return "skipped: invalid target url"
        val matches = candidates()
            .filterIsInstance<List<*>>()
            .filter { it.size == 4 && it[0] == OFFICIAL }
        if (matches.size != 1) return "skipped: ${matches.size} matching lists"
        @Suppress("UNCHECKED_CAST")
        (matches[0] as MutableList<Any?>)[0] = targetUrl
        return "applied"
    }
}
