package io.orionexp

/** Shared between the module app (writer) and the hooked process (read only). */
object BridgeSettings {
    const val GROUP = "bridge"
    const val KEY_DISABLED = "disabled"
    const val KEY_HIDE_DEBUG = "hide_debug"
    const val KEY_CUSTOM_URL = "custom_url"
    const val KEY_VERBOSE_LOG = "verbose_log"
    const val TARGET_PACKAGE = "com.orion.store"

    const val DEFAULT_EXPANSION_URL = "https://rkorona.github.io/OrionExp/apps.json"
    const val DEFAULT_NODEBUG_URL = "https://rkorona.github.io/OrionExp/apps-nodebug.json"

    fun resolveUrl(customUrl: String?, hideDebug: Boolean): String {
        val trimmed = customUrl?.trim().orEmpty()
        if (trimmed.isNotEmpty() && trimmed.startsWith("https://")) {
            return trimmed
        }
        return if (hideDebug) DEFAULT_NODEBUG_URL else DEFAULT_EXPANSION_URL
    }
}
