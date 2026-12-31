# 02 — 系统架构与数据流

## 1. 架构原则

1. **Core owns capability; Bridge owns integration.** Root 下载、校验、缓存、索引和安装逻辑属于 Core/Index，不写入 Hook 回调。
2. **No APK patching.** 不修改、重签或重新打包 Orion Store。
3. **Fail closed for install, fail open for UI.** 安装校验失败必须阻止安装；Hook 失败必须放弃扩展而让 Orion 继续运行。
4. **No hidden privilege escalation.** Root 权限由 KernelSU 明确授权，Bridge 只调用固定命令，不提供任意 shell API。
5. **Static-first distribution.** 公共索引优先通过版本化静态 JSON 分发；云端索引构建与设备侧安装解耦。
6. **Upstream-specific adapters.** Orion、Magisk Repo、Shizuku、GitHub 等都有独立 Adapter，不把不同格式塞进一个通用解析器。

## 2. 逻辑组件

```mermaid
flowchart TB
  subgraph Cloud[云端索引层]
    GH[GitHub Search / Releases]
    GL[GitLab / Codeberg]
    SRC[用户提交 / 其他索引源]
    DISC[Discovery Workers]
    PARSE[Metadata Parsers]
    REVIEW[Validation / Dedup / Policy]
    STORE[Versioned Static Catalog]
    GH --> DISC
    GL --> DISC
    SRC --> DISC
    DISC --> PARSE --> REVIEW --> STORE
  end

  subgraph Device[设备侧]
    KSU[KernelSU Core Module]
    WEB[KernelSU WebUI]
    CLI[orionctl]
    CACHE[Local Cache / DB]
    BRIDGE[LSPosed Bridge APK]
    IPC[Bounded IPC / Command Adapter]
    ORION[Original Orion Store]
    KSU --> CLI
    WEB --> CLI
    CLI --> CACHE
    CLI <--> STORE
    BRIDGE <--> IPC
    IPC <--> CLI
    ORION <--> BRIDGE
  end
```

## 3. 组件职责

### 3.1 Index Pipeline

- 定时和手动触发发现任务。
- 维护搜索 Query、来源清单、分页游标与上次扫描位置。
- 获取仓库元数据和 Release 列表。
- 解析可下载资产并生成候选记录。
- 执行去重、风险标记、数据质量检查。
- 生成 `catalog-index.json`、按类别拆分的索引、校验清单和构建报告。
- 不在未审查状态下生成“可信/官方”标签。

### 3.2 KernelSU Core

- 安装到 `/data/adb/modules/orion_expansion`（最终 modid 发布前固定）。
- 负责本地 `orionctl` 命令、数据缓存目录、下载暂存目录、安装日志和 WebUI。
- `service.sh` 只做必要的晚启动检查/按配置启动轻量任务，不做全量网络爬取。
- 默认不创建 `system/` 覆盖、不写 `system.prop`、不注入 `initrc`。
- 未确认存在 SELinux 访问需求前，不新增 `sepolicy.rule`。

### 3.3 LSPosed Bridge

- 一个独立 APK，同时承载现代 Xposed 模块入口与受控的 Bridge Service/设置页面。
- 在 LSPosed Manager 中由用户仅对 `com.orion.store` 开启作用域。
- Hook 只做参数/返回数据适配和 UI 入口集成；网络请求、下载和 Root 命令转发给 Core。
- Hook 失败、版本不支持、IPC 不可用时记录诊断并跳过，不阻断 Orion 原流程。
- 以 `libxposed API 102` 为默认目标；API 版本必须固定并在 CI 里检查。

### 3.4 Orion Adapter

- `DeveloperConfigAdapter`：生成 Orion 可读取的配置和应用列表，作为稳定集成方式。
- `RuntimeHookAdapter`：针对具体 Orion 版本 Hook 目录加载链，作为深度集成方式。
- `MagiskRepoAdapter`：解析 Alt Repo v1/v2 及后续仓库。
- `ShizukuCatalogAdapter`：仅在需要时适配 Shizuku 公共目录，不与 Android 应用发现逻辑混用。

## 4. 数据流

### 4.1 索引构建

1. Scheduler 生成一批搜索任务。
2. Discovery Worker 调用 GitHub Search/Repositories API。
3. 对命中的仓库请求仓库信息和 Releases。
4. Asset Parser 按扩展名、文件名和 Release metadata 识别安装包。
5. 能解析 APK 时使用受控工具提取 packageName、version、ABI、签名摘要。
6. Data Validator 进行格式、字段、重复、恶意内容启发式和来源检查。
7. Publisher 生成版本化 JSON 与 `manifest.sha256`。
8. 设备侧按 ETag/版本拉取差异，并保留上一份可用索引。

### 4.2 设备搜索与下载

```mermaid
sequenceDiagram
  participant UI as WebUI / Orion
  participant C as Core CLI / Bridge
  participant I as Index Cache
  participant U as Upstream Host
  UI->>C: search(query, filters)
  C->>I: read local index
  I-->>C: candidate records
  C-->>UI: ranked results + provenance
  UI->>C: prepareDownload(assetId)
  C->>U: conditional / streamed download
  U-->>C: file + headers
  C->>C: SHA-256 + size + metadata validation
  C-->>UI: verified / rejected + report
```

### 4.3 Orion 兼容路径

- 稳定路径：扩展配置由聚合器产出，Orion 通过它自己的 Developer Config 功能读取。
- 深度路径：Hook Orion 数据层，在内存中合并扩展记录；不得在 Hook 内进行长时间网络访问。
- 两条路径都应以 `sourceId`、`sourceUrl`、`upstreamRepo` 标记数据归属。

## 5. 进程与 IPC 设计

初始版本不承诺立即实现常驻 Root Daemon。采用“按需调用”作为 MVP：

- WebUI 通过 KernelSU Manager 提供的 WebUI API 执行固定 `orionctl` 子命令。
- Bridge APK 的受控 Service 为 Orion Hook 进程提供只读查询与受限操作。
- Bridge Service 获得 KernelSU Root 授权后，调用 Core 的固定命令接口；不给 Orion 进程任意 `su -c` 能力。
- IPC 需要请求 ID、超时、协议版本、操作 allowlist 和最大响应大小。

推荐先验证 `libxposed/service` 是否满足模块进程与模块 APK 的配置/文件通信；如不适合承载业务请求，则实现独立 Binder Service。独立 Binder Service 必须校验调用 UID、调用包名、请求权限和操作列表。不要依赖 LSPosed 的 `lspctl`，其官方定位为人工调试 CLI，输出和协议不稳定。

## 6. 缓存与离线

- `catalog`：上次成功同步的公共索引。
- `source-state`：来源 ETag、更新时间、失败计数和退避截止时间。
- `download-cache`：下载中的临时文件和已验证文件。
- `install-history`：安装事务记录。
- UI 首屏必须能从本地缓存快速绘制；网络刷新后台执行。
- 新索引校验失败时不覆盖 last-known-good 数据。

## 7. 扩展性

所有外部平台都实现统一 `SourceProvider` 接口，但具体解析器保留平台差异：

- `search(query, cursor)`
- `getRepository(repoRef)`
- `listReleases(repoRef, options)`
- `resolveAsset(assetRef)`
- `getRateLimitState()`

统一接口只规范输入输出，不抹平平台身份验证和 API 限制。
