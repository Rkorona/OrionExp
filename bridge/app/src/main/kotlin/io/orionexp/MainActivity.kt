package io.orionexp

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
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
                    val hideDebug = remember(prefs) {
                        mutableStateOf(prefs?.getBoolean(BridgeSettings.KEY_HIDE_DEBUG, false) == true)
                    }
                    val izzy = remember(prefs) {
                        mutableStateOf(prefs?.getBoolean(BridgeSettings.KEY_SOURCE_IZZY, false) == true)
                    }
                    val fdroid = remember(prefs) {
                        mutableStateOf(prefs?.getBoolean(BridgeSettings.KEY_SOURCE_FDROID, false) == true)
                    }
                    val lsposed = remember(prefs) {
                        mutableStateOf(prefs?.getBoolean(BridgeSettings.KEY_SOURCE_LSPOSED, false) == true)
                    }
                    val verboseLog = remember(prefs) {
                        mutableStateOf(prefs?.getBoolean(BridgeSettings.KEY_VERBOSE_LOG, false) == true)
                    }
                    val savedCustomUrl = remember(prefs) {
                        mutableStateOf(prefs?.getString(BridgeSettings.KEY_CUSTOM_URL, "").orEmpty())
                    }
                    var urlInput by remember(prefs) {
                        mutableStateOf(prefs?.getString(BridgeSettings.KEY_CUSTOM_URL, "").orEmpty())
                    }
                    var urlNotice by remember { mutableStateOf("") }
                    val effectiveUrl = BridgeSettings.resolveUrl(
                        savedCustomUrl.value, hideDebug.value, izzy.value, fdroid.value, lsposed.value,
                    )

                    Column(
                        modifier = Modifier
                            .padding(innerPadding)
                            .padding(horizontal = 8.dp, vertical = 4.dp)
                            .verticalScroll(rememberScrollState()),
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
                                    "重启 Orion 后生效；无法识别目录地址时保持官方目录"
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
                        ListItem(
                            headlineContent = { Text("隐藏 Debug 构建") },
                            supportingContent = {
                                Text(
                                    if (savedCustomUrl.value.isNotBlank()) {
                                        "当前使用自定义目录 URL，此开关暂不覆盖自定义地址"
                                    } else {
                                        "切换到不含 Debug 构建的目录，重启 Orion 后生效"
                                    }
                                )
                            },
                            trailingContent = {
                                Switch(
                                    checked = hideDebug.value,
                                    enabled = prefs != null && enabled.value,
                                    onCheckedChange = {
                                        hideDebug.value = it
                                        prefs?.edit()?.putBoolean(BridgeSettings.KEY_HIDE_DEBUG, it)?.apply()
                                    },
                                )
                            },
                        )
                        listOf(
                            Triple("IzzyOnDroid 源", BridgeSettings.KEY_SOURCE_IZZY, izzy),
                            Triple("F-Droid 源", BridgeSettings.KEY_SOURCE_FDROID, fdroid),
                            Triple("LSPosed 模块源", BridgeSettings.KEY_SOURCE_LSPOSED, lsposed),
                        ).forEach { (title, key, state) ->
                            ListItem(
                                headlineContent = { Text(title) },
                                supportingContent = {
                                    Text(
                                        if (savedCustomUrl.value.isNotBlank()) {
                                            "使用自定义目录 URL 时不可用"
                                        } else {
                                            "仅提供最新版本，重启 Orion 后生效"
                                        }
                                    )
                                },
                                trailingContent = {
                                    Switch(
                                        checked = state.value,
                                        enabled = prefs != null && enabled.value && savedCustomUrl.value.isBlank(),
                                        onCheckedChange = {
                                            state.value = it
                                            prefs?.edit()?.putBoolean(key, it)?.apply()
                                        },
                                    )
                                },
                            )
                        }
                        ListItem(
                            headlineContent = { Text("调试日志") },
                            supportingContent = { Text("输出详细的模块加载与版本信息到 LSPosed 日志") },
                            trailingContent = {
                                Switch(
                                    checked = verboseLog.value,
                                    enabled = prefs != null,
                                    onCheckedChange = {
                                        verboseLog.value = it
                                        prefs?.edit()?.putBoolean(BridgeSettings.KEY_VERBOSE_LOG, it)?.apply()
                                    },
                                )
                            },
                        )
                        Column(
                            modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            Text("自定义目录 URL", style = MaterialTheme.typography.titleSmall)
                            OutlinedTextField(
                                value = urlInput,
                                onValueChange = {
                                    urlInput = it
                                    urlNotice = ""
                                },
                                enabled = prefs != null,
                                singleLine = true,
                                modifier = Modifier.fillMaxWidth(),
                                placeholder = { Text("留空使用默认源（仅支持 https://）") },
                            )
                            Text(
                                "当前生效：$effectiveUrl",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                            if (urlNotice.isNotEmpty()) {
                                Text(
                                    urlNotice,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.primary,
                                )
                            }
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Button(
                                    enabled = prefs != null,
                                    onClick = {
                                        val trimmed = urlInput.trim()
                                        if (trimmed.isNotEmpty() && !trimmed.startsWith("https://")) {
                                            urlNotice = "只支持以 https:// 开头的地址"
                                            return@Button
                                        }
                                        savedCustomUrl.value = trimmed
                                        urlInput = trimmed
                                        prefs?.edit()?.putString(BridgeSettings.KEY_CUSTOM_URL, trimmed)?.apply()
                                        urlNotice = if (trimmed.isEmpty()) "已恢复默认源，重启 Orion 后生效" else "已保存，重启 Orion 后生效"
                                    },
                                ) {
                                    Text("保存")
                                }
                                OutlinedButton(
                                    enabled = prefs != null,
                                    onClick = {
                                        urlInput = ""
                                        savedCustomUrl.value = ""
                                        prefs?.edit()?.putString(BridgeSettings.KEY_CUSTOM_URL, "")?.apply()
                                        urlNotice = "已恢复默认源，重启 Orion 后生效"
                                    },
                                ) {
                                    Text("恢复默认")
                                }
                            }
                            if (orion != null) {
                                OutlinedButton(
                                    modifier = Modifier.fillMaxWidth(),
                                    onClick = {
                                        packageManager
                                            .getLaunchIntentForPackage(BridgeSettings.TARGET_PACKAGE)
                                            ?.let(::startActivity)
                                    },
                                ) {
                                    Text("打开 Orion Store")
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
