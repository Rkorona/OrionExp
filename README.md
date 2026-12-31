# Orion Expansion — 设计与开发总纲

> 文档版本：0.1.0-draft  
> 状态：架构基线 / 开发前设计  
> 日期：2026-12-31  
> 项目代号：Orion Expansion（暂定名；第三方非官方扩展项目）

## 1. 项目定位

Orion Expansion 是一套面向 Android Root 设备的应用与模块发现、分发、更新和管理扩展。它以 KernelSU 模块作为设备侧核心，以独立索引流水线提供广泛的 GitHub 项目发现能力，以 LSPosed Bridge 在用户明确启用时增强原版 Orion Store 的运行时体验。

项目不 Fork、不修改、不重新打包、不重新签名 Orion Store。原版 Orion Store 的安装包、签名和官方更新渠道保持不变。Orion Expansion 的 Root 核心必须能脱离 Orion 独立工作；LSPosed 集成只是可选适配层，不是核心服务的启动前提。

**项目名称目前只是工作名称。** 项目不得暗示自己由 Orion Store 作者开发或获得官方背书；发布前需要确认命名、图标和商标使用不会造成混淆。

## 2. 核心目标

1. 建立比单一人工收录列表更广的 Android 项目发现能力，重点覆盖 GitHub Releases、GitLab、Codeberg 和用户自定义源。
2. 识别 Android APK / APK Bundle 与 KernelSU、Magisk、APatch 模块包，统一解析版本、架构、包名/模块 ID、资产和校验信息。
3. 提供来源可追溯、可校验、可回滚的下载与安装流程。
4. 在设备上提供 KernelSU WebUI 和 Root 管理能力。
5. 通过 LSPosed Modern Xposed API 102，在不改变 Orion APK 的前提下增强 Orion 的数据层；Hook 失败时必须安全降级。
6. 让索引、Core、Bridge 三部分有独立版本和清晰接口，避免把业务逻辑塞进启动脚本或 Hook 类。

## 3. 非目标

- 不承诺“抓取 GitHub 上全部 Android 项目”。GitHub 搜索有结果上限和速率限制，索引只能做到可解释的高覆盖率。
- 不绕过 GitHub API 限额、登录限制、仓库访问控制或上游下载政策。
- 不自动信任并静默刷入未知 Root 模块。
- 不要求修改 `/system`、不替换系统 APK、不关闭 SELinux、不要求安装 OverlayFS metamodule。
- 不把 LSPosed 私有 CLI 当成稳定控制 API；不依赖 LSPosed 内部未公开协议。
- 不复制 Orion-Data 目录并去除其版权声明、许可或来源标注。

## 4. 组件总览

| 组件 | 交付物 | 主要责任 | 是否必需 |
|---|---|---|---|
| Index Pipeline | GitHub Actions + 静态 JSON/压缩索引 | 发现、审查、解析、生成公共索引 | 核心 |
| Expansion Core | KernelSU ZIP 模块 | 本地 CLI、缓存、下载校验、模块管理、WebUI | 核心 |
| Expansion Bridge | LSPosed 模块 APK | 只在 Orion 进程内做兼容性受控的运行时集成 | 可选 |
| Orion Adapter | 配置聚合器 + Hook 适配器 | 对接 Orion 官方目录与扩展目录 | 可选，但推荐 |

## 5. 推荐技术基线

| 层 | 技术决策 | 说明 |
|---|---|---|
| KernelSU Core | Shell 引导 + Rust `orionctl` | 启动脚本保持薄；复杂逻辑用可测试二进制实现 |
| Core WebUI | TypeScript + Vite + React | 运行于 KernelSU Manager WebView；视觉采用 Material 3 Expressive 风格 |
| Bridge | Kotlin + Android Gradle Plugin | 独立 APK；无须修改 Orion APK |
| Hook API | `io.github.libxposed:api:102.0.0` | 新模块以 Modern Xposed API 102 为目标，具体依赖发布前再锁定 |
| Bridge Service | `io.github.libxposed:service:102.0.1` 或受控 Binder 服务 | 负责模块 APK 与目标进程侧通信；先做 POC 验证可用能力 |
| 索引流水线 | Python 3.12+（先锁定 CI 实际版本） | GitHub Actions 定时/手动执行，产出可追溯索引 |
| 公共数据分发 | GitHub Pages / Releases / Raw JSON | 初期使用静态文件，避免运营服务器成为单点 |
| 本地配置 | JSON + SQLite（按需） | 先用轻量 JSON/SQLite，不引入复杂数据库服务 |

## 6. 已知 Orion 集成入口

当前检查的 Orion Store 源码中：

- `Repository.loadCatalog(...)` 是目录加载入口。
- `Repository.loadCatalogFromHosts(...)` 会依次尝试官方配置、应用目录和镜像地址。
- `StoreConfig` 有 `appsJsonUrl`、`mirrorJsonUrl` 等字段。
- Settings 中有 Developer Config 开关和 `devConfigUrl`，可加载独立配置。
- Developer Config 当前是隔离配置路径，不等于“把自定义目录追加到官方目录”。
- Magisk 列表由独立的 `MagiskRepo` 加载，当前默认读取 Magisk Modules Alt Repo 的 v1/v2 JSON。
- Shizuku 应用列表也有独立数据仓库。

因此集成分两步：

**稳定路径（先做）：** 提供兼容 Orion 配置格式的聚合 `config.json` 和 `apps.json`，在 Orion 设置里由用户主动填入 Developer Config 地址。聚合器从官方源读取并保留归属信息，再合并扩展目录；不得覆盖或丢失用户原有配置。

**深度路径（后做）：** Bridge Hook Orion 数据层，在准确识别上游版本、类名、方法签名和数据模型后，把扩展记录合并到 Orion 内存中的目录模型。不能仅凭方法名就假设 Kotlin suspend 方法可用普通同步 Hook 修改；必须用对应 APK 做 DEX 检查和实机 POC。

## 7. 开发顺序

1. **文档和契约冻结**：确认命名、功能边界、数据 schema、Core/Bridge IPC、权限模型。
2. **Bridge POC**：目标作用域只选 `com.orion.store`；确认模块加载、API 102 生命周期、目标版本指纹和安全退出。
3. **索引 MVP**：GitHub Repository Search + Releases + APK/ZIP 元数据提取，先输出只读候选库。
4. **KernelSU Core MVP**：模块安装/卸载、CLI、WebUI、缓存、哈希验证和下载。
5. **Orion 稳定聚合**：官方目录 + 扩展目录，保留来源、许可与归因。
6. **Orion 深度 Hook**：仅在稳定聚合路径跑通后做；每个上游版本有适配器和兼容测试。
7. **模块仓库**：KernelSU / Magisk / APatch 多格式适配、安装检查、回滚与恢复。
8. **发布**：独立 ZIP、Bridge APK、索引数据和校验清单。

## 工程骨架与 Android 项目放置

本仓库结构骨架位于 `bridge/`、`core/module/`、`webui/`、`native/`、`indexer/` 和 `adapters/`。其中多数目录当前是占位说明，并非已实现代码。你在 Android Studio 创建的 Bridge Gradle 工程应将**项目根目录内容**放入 `bridge/`，具体见 [Android 项目放置指南](docs/11-android-project-placement.md)。

当前组件完成状态见 [SCAFFOLD_STATUS.md](SCAFFOLD_STATUS.md)。

## 8. 文档导航

- [产品需求与功能范围](docs/01-product-requirements.md)
- [系统架构与数据流](docs/02-architecture.md)
- [项目目录结构](docs/03-project-structure.md)
- [KernelSU Core 与 Bridge 技术设计](docs/04-runtime-and-module-design.md)
- [GitHub 索引与多源设计](docs/05-indexing-and-sources.md)
- [Orion Store 兼容与 Hook 设计](docs/06-orion-integration.md)
- [数据契约](docs/07-data-contract.md)
- [安全、权限与兼容性](docs/08-security-and-compatibility.md)
- [测试、构建与发布](docs/09-testing-build-release.md)
- [开发路线与里程碑](docs/10-roadmap.md)
- [Android Studio 项目放置指南](docs/11-android-project-placement.md)
- [架构决策记录](docs/adr/README.md)
- [应用条目 JSON 示例](schemas/app-record.example.json)
- [模块条目 JSON 示例](schemas/module-record.example.json)

## 9. 当前设备验证基线

根据用户提供的设备截图，当前开发验证设备为 Samsung Galaxy S25 Ultra，KernelSU LKM 正常运行，KernelSU Manager 显示版本 `samsung-v2.2 (32687-5)`，Zygisk Next `1.5.3` 已启用，LSPosed `2.2.3 (7982)` 已启用，SELinux 为 Enforcing。截图未充分证明 Android API Level、KernelSU Kernel UAPI、ZygiskNext 的完整兼容矩阵，因此首次运行时必须通过设备诊断命令读取真实值，不把截图上的版本号推导为 API 兼容结论。

建议开发测试时暂时保持现有环境不变；先记录 `getprop ro.build.version.sdk`、`uname -a`、KernelSU 版本/UAPI、LSPosed 版本、ZygiskNext 版本和 ABI，再决定是否升级任何底层框架。

## 10. 参考资料

- KernelSU Module Guide: <https://kernelsu.org/guide/module.html>
- KernelSU Module WebUI: <https://kernelsu.org/guide/module-webui.html>
- LSPosed Framework / Modern Xposed API: <https://github.com/LSPosed/LSPosed>
- libxposed API 102: <https://github.com/libxposed/api>
- libxposed Service: <https://github.com/libxposed/service>
- Zygisk Next: <https://github.com/Dr-TSNG/ZygiskNext>
- GitHub Search REST API: <https://docs.github.com/en/rest/search/search>
- GitHub REST rate limits: <https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api>
- Orion Store: <https://github.com/RookieEnough/Orion-Store>
- Orion Data: <https://github.com/RookieEnough/Orion-Data>

---

**文档状态说明：** 本套文档是可以开始工程搭建的设计基线，不代表每个 API、Hook 签名和 IPC 细节已通过设备验证。所有标为“待 POC”的接口在完成实际代码与测试前都不得视为已实现。
