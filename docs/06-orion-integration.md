# 06 — Orion Store 兼容与运行时集成

## 1. 已知源码结构

基于当前公开的 Orion-Store / Orion-Data 源码检查，关键点如下。上游会继续变化，开始实现前必须重新同步目标 commit 并核对。

| 文件 / 符号 | 当前可见职责 | 设计用途 |
|---|---|---|
| `data/Repository.kt` / `loadCatalog()` | 远程/本地目录加载总入口 | 深度 Hook 候选，不假设签名稳定 |
| `Repository.loadCatalogFromHosts()` | 遍历配置、应用目录和镜像源 | 观察配置加载和镜像 fallback |
| `data/Models.kt` / `StoreConfig` | 包含 `appsJsonUrl`、`mirrorJsonUrl` 等配置 | 兼容配置 schema |
| `data/Models.kt` / `Defaults` | 官方 GitHub/GitLab/Codeberg/JSDelivr 默认地址 | 建立官方数据来源映射 |
| `ui/Settings.kt` / `DevConfigEditor` | 用户设置 Developer Config URL | 稳定接入入口 |
| `data/MagiskRepo.kt` | Magisk v1/v2 Alt Repo 加载 | 模块仓库独立适配 |
| `data/ShizuRepo.kt` | awesome-shizuku 数据来源 | 未来可选适配 |
| `data/RepoDetect.kt` | 解析仓库元信息、Android 包名等 | 研究其已实现的来源检测能力，避免重复造轮子 |

上游参考：
- <https://github.com/RookieEnough/Orion-Store>
- <https://github.com/RookieEnough/Orion-Data>

## 2. 稳定集成路径：Developer Config 聚合器

### 2.1 原理

Orion Settings 中已有 Developer Config 功能，设置一个外部 `config.json`。其配置要求至少有非空 `appsJsonUrl`，可带 `mirrorJsonUrl`。当前路径是“使用独立开发者配置”，不是直接把数据追加到官方配置。

因此本项目部署一个静态聚合器：

1. 从 Orion 官方配置/目录 URL 拉取官方数据。
2. 从 Expansion 索引读取扩展记录。
3. 通过适配器转换为 Orion 当前可识别的 `apps.json` 格式。
4. 根据稳定去重键合并，但保留 `provenance` 与上游来源。
5. 生成兼容的 `config.json`、`apps.json`。
6. 用户在 Orion Developer Config 中填入本项目 `config.json` URL。

### 2.2 重要限制

- 不能把官方 Orion-Data 目录当成无版权的公共数据复制。若聚合、缓存或再分发官方数据，应遵守 Orion-Data 当前许可证和 NOTICE 的署名/再分发要求。
- 不去除来源、版权、作者、license 和原始项目 URL。
- 聚合器需要区分“官方收录”和“扩展发现”，避免误导用户认为扩展条目已经经过 Orion 作者审核。
- 版本升级时先验证当前 Orion 仍能解析输出结构，再发布新 schema。
- 如果 Orion 默认配置发生变化，聚合器必须告警而不是继续发布半兼容 JSON。

**无自动回退（基于源码 26afcfb 的 `Repository.loadCatalog`）：** Developer Config 加载失败时不会改走官方源。开启“加载本地数据”时使用内置目录，否则报错；界面上已缓存的目录可能仍在。恢复官方源需要用户手动关闭该开关。

**镜像数据（26afcfb）：** 目录刷新以 `withMirror = false` 调用 `loadCatalog`，不下载 `mirrorJsonUrl`。聚合器只输出 `config.json` 和 `apps.json`；扩展条目在 `apps.json` 中自带版本与变体，打开详情时 Orion 向仓库主机查询 Release。待实机验证。

### 2.3 推荐配置示意

```json
{
  "appsJsonUrl": "https://example.invalid/orion-expansion/apps.json",
  "announcement": "Orion Expansion aggregation source",
  "changelog": "Expansion catalog snapshot"
}
```

以上只是字段示意，不是可用服务地址。正式配置必须遵从 Orion 当前 `StoreConfig` schema。

## 3. 深度集成路径：LSPosed Bridge

### 3.1 目标

让扩展目录记录可以显示在 Orion 原有目录和详情体系中，并尽量复用原版列表、搜索和详情 UI。不能通过修改 APK 或将自定义代码重新打包进 Orion 实现。

**混淆（源码 26afcfb）：** release 构建启用了 `isMinifyEnabled`，`proguard-rules.pro` 未保留 `Repository`。APK 中的类名和方法名大概率已混淆，不能按源码名称查找；需要用 DexKit 按特征定位，或按版本维护映射。待反编译 APK 确认。

**包可见性：** Orion 声明了 `QUERY_ALL_PACKAGES`，预计 Bridge 的 Binder 通信不受包可见性限制，仍需实机验证。

### 3.2 Hook 设计原则

- 以数据层优先，不先 Hook Compose UI。
- 只 Hook 一两个稳定边界，避免散布多个内部 Hook。
- 运行时读取扩展索引缓存；Hook 回调不执行网络请求。
- 对不支持的 Orion 版本不做注入，并在 Bridge 设置页显示原因。
- 官方数据与扩展数据需有独立来源标记。

### 3.3 版本适配

建立 `OrionBuildProfile`：

```text
OrionBuildProfile
  - packageName: com.orion.store
  - versionName
  - versionCode
  - apkSignerSha256
  - dexFingerprint
  - supportedFeatures[]
  - targetClassNames[]
  - targetMethodDescriptors[]
  - adapterVersion
```

只有所有必需字段匹配时才启用 Hook。包名匹配只是第一道检查，不足以证明内部方法签名兼容。

### 3.4 Hook 执行步骤

1. `onPackageLoaded` 发现目标包。
2. 检查类加载器、版本、签名和 DEX 指纹。
3. 装载对应 `OrionBuildProfile`。
4. 查找准确类/方法/字段并验证参数数量、类型、返回类型。
5. 安装“observe-only” Hook，记录实际调用与时序。
6. 进入兼容测试后才注入只读扩展条目。
7. 出现异常时禁用当前 Hook feature flag，并保留原始返回值。

### 3.5 Kotlin suspend 方法风险

当前源码候选 `Repository.loadCatalog()` 是 `suspend` 方法。Kotlin suspend 编译后通常会将 Continuation 作为参数，并通过恢复 Continuation 返回结果；不能按普通同步方法处理。实现前必须检查对应 APK 的 DEX 签名和调用链，确定是 Hook suspend 函数入口、返回恢复点，还是改在下游 `AppItem` 列表处理边界注入。

没有完成目标 APK 反编译、调用栈验证和真实设备日志前，不在代码里硬编码猜测的 Hook 签名。

## 4. 官方目录与扩展条目的映射

将 Expansion `AppRecord` 转换为 Orion 的 `AppItem` 时，至少映射：
- `id`：稳定本地 ID；需避免与 Orion 官方 ID 冲突。
- `name`、`description`、`icon`、`category`、`author`。
- `packageName`、`repoUrl`、`githubRepo` / `gitlabRepo` / `codebergRepo`。
- `version`、`latestVersion`、`variants`、`availableVersions`。
- `screenshots`、`officialSite`、`releaseNotes`。
- 原始 `sourceId` 和 `sourceUrl` 放入 Bridge 外部 provenance map，不能假设 Orion `AppItem` 永远有该字段。

安装/更新之前仍由 Core 重新解析资产并校验包名、签名和哈希，不完全信任 Orion 卡片数据。

## 5. Magisk / KernelSU 模块目录

Orion 当前 Magisk 页面使用单独数据仓库，不应假设其与 Android `AppItem` 使用同一模型。

实施策略：
- 先用 Core WebUI 提供完整模块索引和安装流程。
- 稳定配置聚合器暂不声称能自动扩展 Orion Magisk 标签页。
- 研究 `MagiskRepo` 的 JSON v1/v2 解码器和 UI 消费模型后，再为对应 Orion 版本开发独立 `MagiskAdapter` Hook。
- Hook 不支持时用户仍可在 KernelSU WebUI 管理模块。

## 6. 功能降级矩阵

| 状态 | 行为 |
|---|---|
| Core + Bridge + LSPosed 均可用 | Core 完整功能；Orion 深度集成 |
| Core 可用，Bridge 关闭 | Core WebUI 完整工作；Orion 保持原版 |
| Core 可用，LSPosed 不可用 | Core WebUI 完整工作；Bridge 显示未激活 |
| Orion 版本不支持 | 禁用该版本 Adapter；不影响 Orion 启动 |
| Core 暂时不可用 | Orion 保留官方目录；扩展入口显示不可用 |
| 索引过期/离线 | 展示 last-known-good 数据和最后同步时间 |
