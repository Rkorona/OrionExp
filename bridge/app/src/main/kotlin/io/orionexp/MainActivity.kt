package io.orionexp

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.ListItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import io.github.libxposed.service.XposedService
import io.github.libxposed.service.XposedServiceHelper
import io.orionexp.hook.CatalogRedirect
import io.orionexp.ui.theme.ComposeEmptyActivityTheme

// The helper accepts listeners for the whole process, so state lives outside the activity.
private object FrameworkConnection : XposedServiceHelper.OnServiceListener {
    var service by mutableStateOf<XposedService?>(null)

    init {
        XposedServiceHelper.registerListener(this)
    }

    override fun onServiceBind(service: XposedService) {
        this.service = service
    }

    override fun onServiceDied(service: XposedService) {
        this.service = null
    }
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val orion = runCatching {
            packageManager.getPackageInfo(BridgeSettings.TARGET_PACKAGE, 0)
        }.getOrNull()
        val orionText = orion?.let { "${it.versionName} (${it.longVersionCode})" } ?: "未安装"
        setContent {
            ComposeEmptyActivityTheme {
                Scaffold(modifier = Modifier.fillMaxSize()) { innerPadding ->
                    val service = FrameworkConnection.service
                    val prefs = service?.getRemotePreferences(BridgeSettings.GROUP)
                    val enabled = remember(prefs) {
                        mutableStateOf(prefs?.getBoolean(BridgeSettings.KEY_DISABLED, false) != true)
                    }
                    Column(
                        modifier = Modifier.padding(innerPadding).padding(8.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        ListItem(
                            headlineContent = { Text("框架") },
                            supportingContent = {
                                Text(
                                    service?.let { "${it.frameworkName} ${it.frameworkVersion} · API ${it.apiVersion}" }
                                        ?: "未连接：请在 LSPosed 中启用本模块"
                                )
                            },
                        )
                        ListItem(
                            headlineContent = { Text("Orion Store") },
                            supportingContent = { Text(orionText) },
                        )
                        ListItem(
                            headlineContent = { Text("启用扩展目录") },
                            supportingContent = {
                                Text(
                                    if (orion != null && orion.longVersionCode != CatalogRedirect.VERSION_CODE) {
                                        "当前 Orion 版本不受支持（仅支持 3.5.9），不会改动目录"
                                    } else {
                                        "仅支持 Orion 3.5.9，重启 Orion 后生效"
                                    }
                                )
                            },
                            trailingContent = {
                                Switch(
                                    checked = enabled.value,
                                    enabled = prefs != null,
                                    onCheckedChange = {
                                        enabled.value = it
                                        prefs?.edit()?.putBoolean(BridgeSettings.KEY_DISABLED, !it)?.apply()
                                    },
                                )
                            },
                        )
                    }
                }
            }
        }
    }
}
