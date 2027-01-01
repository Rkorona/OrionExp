package io.orionexp.hook

import android.app.Application
import android.app.Instrumentation
import android.util.Log
import io.github.libxposed.api.XposedModule
import io.github.libxposed.api.XposedModuleInterface.ModuleLoadedParam
import io.github.libxposed.api.XposedModuleInterface.PackageReadyParam
import io.orionexp.BridgeSettings

/** Logs environment facts and, redirects the app catalog. */
class BridgeModule : XposedModule() {
    private var processName = "?"

    override fun onModuleLoaded(param: ModuleLoadedParam) {
        processName = param.processName
    }

    override fun onPackageReady(param: PackageReadyParam) {
        if (param.packageName != BridgeSettings.TARGET_PACKAGE || !param.isFirstPackage) return
        try {
            val prefs = getRemotePreferences(BridgeSettings.GROUP)
            if (prefs.getBoolean(BridgeSettings.KEY_DISABLED, false)) {
                info("disabled by user, no hooks installed")
                return
            }
            val verbose = prefs.getBoolean(BridgeSettings.KEY_VERBOSE_LOG, false)
            val hideDebug = prefs.getBoolean(BridgeSettings.KEY_HIDE_DEBUG, false)
            val customUrl = prefs.getString(BridgeSettings.KEY_CUSTOM_URL, "")
            val targetUrl = BridgeSettings.resolveUrl(
                customUrl,
                hideDebug,
                izzy = prefs.getBoolean(BridgeSettings.KEY_SOURCE_IZZY, false),
                fdroid = prefs.getBoolean(BridgeSettings.KEY_SOURCE_FDROID, false),
                lsposed = prefs.getBoolean(BridgeSettings.KEY_SOURCE_LSPOSED, false),
            )
            if (verbose) {
                info(
                    "loaded package=${param.packageName} process=$processName " +
                        "classLoader=${param.classLoader.javaClass.name} " +
                        "framework=$frameworkName $frameworkVersion ($frameworkVersionCode) api=$apiVersion"
                )
            }
            installProbe(param.applicationInfo.sourceDir, targetUrl, verbose)
        } catch (t: Throwable) {
            // Only the exception type: messages may carry paths or user data.
            log(Log.ERROR, TAG, "probe setup failed: ${t.javaClass.name}")
        }
    }

    private fun installProbe(apkPath: String, targetUrl: String, verbose: Boolean) {
        val onCreate = Instrumentation::class.java
            .getDeclaredMethod("callApplicationOnCreate", Application::class.java)
        hook(onCreate).intercept { chain ->
            // Before proceed(): Orion must not have read the mirror list yet.
            try {
                val app = chain.getArg(0) as Application
                val pkg = app.packageManager.getPackageInfo(app.packageName, 0)
                if (verbose) {
                    info("target versionName=${pkg.versionName} versionCode=${pkg.longVersionCode} url=$targetUrl")
                }
                info("catalog redirect ${CatalogRedirect.apply(app.classLoader, apkPath, targetUrl)}")
            } catch (t: Throwable) {
                log(Log.ERROR, TAG, "probe failed: ${t.javaClass.name}")
            }
            try {
                val app = chain.getArg(0) as Application
                hookModuleList(app.classLoader, apkPath)
            } catch (t: Throwable) {
                log(Log.ERROR, TAG, "module redirect failed: ${t.javaClass.name}")
            }
            chain.proceed()
        }
        if (verbose) info("probe hook installed")
    }

    private fun hookModuleList(classLoader: ClassLoader, apkPath: String) {
        val fetch = ModuleRedirect.find(classLoader, apkPath)
        if (fetch == null) {
            info("module redirect skipped: no unique fetch method")
            return
        }
        hook(fetch).intercept { chain ->
            val urls = ModuleRedirect.rewrite(chain.getArg(0), BridgeSettings.DEFAULT_MODULES_URL)
            if (urls == null) {
                chain.proceed()
            } else {
                val args = chain.args.toTypedArray()
                args[0] = urls
                chain.proceed(args)
            }
        }
        info("module redirect applied")
    }

    private fun info(message: String) = log(Log.INFO, TAG, message)

    private companion object {
        const val TAG = "OrionExpBridge"
    }
}
