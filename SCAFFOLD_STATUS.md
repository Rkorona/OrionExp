# 项目状态

当前版本 v1.3.0 已发布（2027-01-01），实机使用正常。里程碑状态与遗留项见 [开发路线](docs/10-roadmap.md)。发版用 `scripts/publish.sh`。

## 组件状态

| 组件 | 目录 | 当前状态 |
|---|---|---|
| Bridge | `bridge/` | Modern Xposed 入口、目录地址重定向、单测与实机回归（含失败回退）已完成（DexKit 按内容定位目录地址，IzzyOnDroid/F-Droid 源开关；实机环境见 README） |
| KernelSU Core | `core/module/` | 模块 `v1.3.0` 与打包脚本已实现（含 `webroot/`），实机刷入、诊断、WebUI 与模块管理、线上模块目录与确认安装已验证；无守护服务 |
| WebUI | `webui/` | React/Vite/TypeScript 工程已接入 `kernelsu` API，实机同步、搜索、下载、模块管理、诊断、日志已验证 |
| Native | `native/` | `orionctl`（含 `modules` 与 `module-*` 标记管理）已实现，单测通过，ARM64 已编译验证 |
| Indexer | `indexer/` | GitHub 链路、Orion 聚合器、Magisk v1/v2 适配、KernelSU/APatch 规范化、只读模块 ZIP 解析与 F-Droid index-v2 适配已完成，单测通过 |
| Adapters | `adapters/` | 目录占位；现有适配代码在 `indexer/` 与 `bridge/` |
