# Orion Expansion Bridge

LSPosed 模块（libxposed API 102），作用域 `com.orion.store`。仅在 Orion 3.5.9 上把目录地址重定向到扩展目录，其他版本不改动。应用内可停用、隐藏调试版、自定义地址和开启详细日志。

```sh
./gradlew testDebugUnitTest assembleRelease
```

签名配置见根目录 README。
