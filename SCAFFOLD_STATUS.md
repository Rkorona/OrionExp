# 工程骨架状态说明

本包包含 Orion Expansion 的设计文档、目录骨架和组件接入说明，不是已实现的软件，也不包含可安装 ZIP / APK。

## 组件状态

| 组件 | 目录 | 当前状态 |
|---|---|---|
| Bridge | `bridge/` | 已放入 Android Studio 空 Compose 模板；尚未实现 Xposed 入口和 Hook |
| KernelSU Core | `core/module/` | 模块骨架和打包脚本已实现（尚未实机验证）；无守护服务 |
| WebUI | `webui/` | 目录占位；尚未生成 React/Vite 工程 |
| Native | `native/` | `orionctl diagnostics` 已实现 |
| Indexer | `indexer/` | GitHub 最小链路和 Orion 聚合器已实现（聚合结果未实机验证）；APK 包名解析和定时发布工作流已实现；无签名解析 |
| Adapters | `adapters/` | 上游适配器目录占位 |

不要把本目录占位误认为已经可编译的模块。每个组件会在对应里程碑实现并通过测试后，才标记为可用。
