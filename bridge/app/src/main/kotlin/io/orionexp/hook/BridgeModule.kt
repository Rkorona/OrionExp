package io.orionexp.hook

import android.app.Application
import android.app.Instrumentation
import android.util.Log
import io.github.libxposed.api.XposedModule
import io.github.libxposed.api.XposedModuleInterface.ModuleLoadedParam
import io.github.libxposed.api.XposedModuleInterface.PackageReadyParam
import io.orionexp.BridgeSettings

/** Logs environment facts and, on a supported Orion build, redirects the app catalog. */
class BridgeModule : XposedModule() {
    private var processName = "?"

    override fun onModuleLoaded(param: ModuleLoadedParam) {
        processName = param.processName
    }

    override fun onPackageReady(param: PackageReadyParam) {
        if (param.packageName != BridgeSettings.TARGET_PACKAGE || !param.isFirstPackage) return
        try {
            if (getRemotePreferences(BridgeSettings.GROUP)
                    .getBoolean(BridgeSettings.KEY_DISABLED, false)
            ) {
                info("disabled by user, no hooks installed")
                return
            }
            info(
                "loaded package=${param.packageName} process=$processName " +
                    "classLoader=${param.classLoader.javaClass.name} " +
                    "framework=$frameworkName $frameworkVersion ($frameworkVersionCode) api=$apiVersion"
            )
            installProbe()
        } catch (t: Throwable) {
            // Only the exception type: messages may carry paths or user data.
            log(Log.ERROR, TAG, "probe setup failed: ${t.javaClass.name}")
        }
    }

    private fun installProbe() {
        val onCreate = Instrumentation::class.java
            .getDeclaredMethod("callApplicationOnCreate", Application::class.java)
        hook(onCreate).intercept { chain ->
            // Before proceed(): Orion must not have read the mirror list yet.
            try {
                val app = chain.getArg(0) as Application
                val pkg = app.packageManager.getPackageInfo(app.packageName, 0)
                info("target versionName=${pkg.versionName} versionCode=${pkg.longVersionCode}")
                info("catalog redirect ${CatalogRedirect.apply(app.classLoader, pkg.longVersionCode)}")
            } catch (t: Throwable) {
                log(Log.ERROR, TAG, "probe failed: ${t.javaClass.name}")
            }
            chain.proceed()
        }
        info("probe hook installed")
    }

    private fun info(message: String) = log(Log.INFO, TAG, message)

    private companion object {
        const val TAG = "OrionExpBridge"
    }
}
