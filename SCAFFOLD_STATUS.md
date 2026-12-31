# 工程骨架状态说明

第一阶段（Indexer、聚合器、KernelSU 模块骨架与诊断）、M3（Core MVP 与独立 WebUI）、M5（Bridge 目录重定向及实机回归）与 M6（Root 模块解析、适配器与本机管理）已完成。M7（稳定发布）进行中：1.0.0 发布产物可由 `scripts/release.sh` 生成，实机回归与公开发布待完成。可安装 ZIP 由 `core/build.sh` 生成。

## 组件状态

| 组件 | 目录 | 当前状态 |
|---|---|---|
| Bridge | `bridge/` | Modern Xposed 入口、目录地址重定向、单测与实机回归（含失败回退）已完成（仅支持 Orion 3.5.9） |
| KernelSU Core | `core/module/` | 模块 `v0.3.0` 与打包脚本已实现（含 `webroot/`），实机刷入、诊断、WebUI 与模块管理全链路已验证；无守护服务 |
| WebUI | `webui/` | React/Vite/TypeScript 工程已接入 `kernelsu` API，实机同步、搜索、下载、模块管理、诊断、日志已验证 |
| Native | `native/` | `orionctl`（含 `modules` 与 `module-*` 标记管理）已实现，10/10 单测通过，ARM64 已编译验证 |
| Indexer | `indexer/` | GitHub 链路、Orion 聚合器、Magisk v1/v2 适配、KernelSU/APatch 规范化与只读模块 ZIP 解析已完成，31/31 单测通过 |
| Adapters | `adapters/` | 上游适配器目录占位 |

不要把本目录占位误认为已经可编译的模块。每个组件会在对应里程碑实现并通过测试后，才标记为可用。
