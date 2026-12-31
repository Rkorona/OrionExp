# Bridge（Android Studio 项目放置位置）

将 Android Studio 新建的**整个 Android Gradle 项目根目录的内容**放到本目录。

预期布局：

```text
bridge/
├── settings.gradle.kts
├── build.gradle.kts
├── gradle.properties
├── gradlew
├── gradlew.bat
├── gradle/wrapper/
└── app/
    ├── build.gradle.kts
    └── src/main/
        ├── AndroidManifest.xml
        └── java/...
```

如果 Android Studio 生成的目录叫 `OrionBridge/`，应复制 `OrionBridge/` **里面的内容**到这里，而不是把整个目录嵌套成 `bridge/OrionBridge/`。

## 不要复制

- `.gradle/`
- `**/build/`
- `local.properties`（包含本机 Android SDK 路径）
- IDE 本地缓存和临时文件

## 下一步改造

新建的 Empty Activity / Empty Compose Activity 项目目前只是普通 Android APK 工程。放入后还需要：

1. 配置 Modern Xposed / libxposed API 102 依赖与模块元数据。
2. 配置模块入口和 `com.orion.store` 目标作用域。
3. 加入 observe-only 探针，先验证模块加载、目标包名和 ClassLoader。
4. 保留原生 Compose 页面作为 Bridge 的设置与诊断界面。

不要在验证 Hook 前实现修改 Orion 返回值的逻辑。Bridge 的 APK 不能替代 `core/` KernelSU 模块。
