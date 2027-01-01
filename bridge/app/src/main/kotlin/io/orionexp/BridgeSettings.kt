package io.orionexp

/** Shared between the module app (writer) and the hooked process (read only). */
object BridgeSettings {
    const val GROUP = "bridge"
    const val KEY_DISABLED = "disabled"
    const val KEY_HIDE_DEBUG = "hide_debug"
    const val KEY_CUSTOM_URL = "custom_url"
    const val KEY_SOURCE_IZZY = "source_izzy"
    const val KEY_SOURCE_FDROID = "source_fdroid"
    const val KEY_SOURCE_LSPOSED = "source_lsposed"
    const val KEY_VERBOSE_LOG = "verbose_log"
    const val TARGET_PACKAGE = "com.orion.store"

    const val DEFAULT_EXPANSION_URL = "https://rkorona.github.io/OrionExp/apps.json"
    const val DEFAULT_NODEBUG_URL = "https://rkorona.github.io/OrionExp/apps-nodebug.json"

    const val DEFAULT_MODULES_URL = "https://rkorona.github.io/OrionExp/magisk-modules.json"

    fun resolveUrl(
        customUrl: String?,
        hideDebug: Boolean,
        izzy: Boolean = false,
        fdroid: Boolean = false,
        lsposed: Boolean = false,
    ): String {
        val trimmed = customUrl?.trim().orEmpty()
        if (trimmed.isNotEmpty() && trimmed.startsWith("https://")) {
            return trimmed
        }
        // File names match the ones written by orion-aggregate.
        val suffix = (if (izzy) "-izzy" else "") +
            (if (fdroid) "-fdroid" else "") +
            (if (lsposed) "-lsposed" else "") +
            (if (hideDebug) "-nodebug" else "")
        return DEFAULT_EXPANSION_URL.removeSuffix(".json") + suffix + ".json"
    }
}
