package io.orionexp.hook

/**
 * Points Orion's first apps.json mirror at the expansion catalog.
 *
 * Class and field names are R8 output and valid for one build only, see
 * docs/12-orion-3.5.9-profile.md. Orion falls back to the next mirror pair if ours fails.
 */
internal object CatalogRedirect {
    const val VERSION_CODE = 60L
    private const val URL_HOLDER = "o01"
    private const val APPS_LIST_FIELD = "b"
    private const val OFFICIAL =
        "https://raw.githubusercontent.com/RookieEnough/Orion-Data/data/apps.json"
    private const val EXPANSION = "https://rkorona.github.io/OrionExp/apps.json"

    /** Returns a short status for the log. Changes nothing unless every check matches. */
    fun apply(classLoader: ClassLoader, versionCode: Long): String =
        redirect(versionCode) {
            val field = Class.forName(URL_HOLDER, true, classLoader).getDeclaredField(APPS_LIST_FIELD)
            field.isAccessible = true
            field.get(null)
        }

    /** [mirrors] is only read on a supported build, so obfuscated names are never touched elsewhere. */
    fun redirect(versionCode: Long, mirrors: () -> Any?): String {
        if (versionCode != VERSION_CODE) return "skipped: unsupported versionCode $versionCode"
        @Suppress("UNCHECKED_CAST")
        val urls = mirrors() as? MutableList<Any?> ?: return "skipped: field is not a list"
        if (urls.size != 4 || urls[0] != OFFICIAL) return "skipped: unexpected list content"
        urls[0] = EXPANSION
        return "applied"
    }
}
