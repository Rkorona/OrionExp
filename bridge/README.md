# Orion Expansion Bridge

LSPosed 模块（libxposed API 102），作用域 `com.orion.store`。用 DexKit 按内容定位 Orion 的目录地址并重定向到扩展目录；找不到唯一匹配时不改动。应用内可停用、开关 IzzyOnDroid/F-Droid 源（默认关闭）、隐藏调试版、自定义地址和开启详细日志。

```sh
./gradlew testDebugUnitTest assembleRelease
```

签名配置见根目录 README。
