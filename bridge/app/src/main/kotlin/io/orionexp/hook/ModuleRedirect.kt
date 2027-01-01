package io.orionexp.hook

import java.lang.reflect.Method
import org.luckypray.dexkit.DexKitBridge

/**
 * Makes Orion's module page try the merged module list first.
 *
 * The URL list is built on every sync, so there is no static list to patch. Instead the method
 * that fetches the first reachable URL is located through its caller and its argument rewritten.
 */
internal object ModuleRedirect {
    private const val OFFICIAL =
        "https://magisk-modules-alt-repo.github.io/json-v2/json/modules.json"

    /** Returns null unless exactly one fetch method matches. */
    fun find(classLoader: ClassLoader, apkPath: String): Method? {
        System.loadLibrary("dexkit")
        return DexKitBridge.create(apkPath).use { bridge ->
            bridge.findMethod { matcher { usingStrings(OFFICIAL) } }
                .flatMap { it.invokes }
                .filter {
                    it.paramTypeNames.size == 3 &&
                        it.paramTypeNames[0] == "java.util.List" &&
                        it.paramTypeNames[1] == "boolean" &&
                        it.returnTypeName == "java.lang.Object"
                }
                .distinctBy { it.descriptor }
                .singleOrNull()
                ?.getMethodInstance(classLoader)
        }
    }

    /** The replacement list, or null when [urls] belongs to some other request. */
    fun rewrite(urls: Any?, targetUrl: String): List<Any?>? {
        val list = urls as? List<*> ?: return null
        if (list.firstOrNull() != OFFICIAL || !targetUrl.startsWith("https://")) return null
        return listOf<Any?>(targetUrl) + list
    }
}
