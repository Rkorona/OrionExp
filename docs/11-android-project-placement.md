# 11 — Android Studio 项目放置指南

## 目标位置

Android Studio 新建的 LSPosed Bridge Android Application 工程应放在仓库根目录的 `bridge/`。

例如：

```text
OrionExpansion/
└── bridge/
    ├── settings.gradle.kts
    ├── build.gradle.kts
    ├── gradle.properties
    ├── gradle/wrapper/
    └── app/
        ├── build.gradle.kts
        └── src/main/
            ├── AndroidManifest.xml
            └── java/dev/orion/expansion/bridge/
```

## 移动方式

假设 Android Studio 创建了 `OrionBridge/`：

- 把 `OrionBridge/settings.gradle.kts` 放到 `OrionExpansion/bridge/settings.gradle.kts`。
- 把 `OrionBridge/app/` 放到 `OrionExpansion/bridge/app/`。
- 其余 Gradle Wrapper 和根配置文件也放入 `bridge/`。
- 不要把 `OrionBridge/` 整个目录原样放入 `bridge/`，否则会多出一层目录。

## 保留原生界面

Bridge 是一个真正的 Android APK 工程。它可以有 Compose 原生界面，用于显示扩展状态、目标 Orion 版本、Hook 兼容状态、诊断日志和用户设置。它不是另一个应用商店，不重复实现完整 Store UI。

## 普通 Android 模板尚未成为 LSPosed 模块

Empty Activity 项目创建后，还需要改造 Manifest、Gradle 依赖、Modern Xposed 模块元数据、模块入口和作用域配置。先只做 observe-only 探针，不修改 Orion 的业务数据。

## 安全与 Git

不提交 `local.properties`、`.gradle/`、`build/`、签名密钥、个人 Token 或本机路径。首次验证后把真实 Orion APK 的版本号、SHA-256、DEX 指纹和目标方法签名写入兼容性档案。
