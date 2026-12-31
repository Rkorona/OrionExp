package io.orionexp

/** Shared between the module app (writer) and the hooked process (read only). */
object BridgeSettings {
    const val GROUP = "bridge"
    const val KEY_DISABLED = "disabled"
    const val TARGET_PACKAGE = "com.orion.store"
}
