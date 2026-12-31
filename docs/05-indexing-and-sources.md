# 05 — GitHub 索引与多源发现设计

## 1. 基本判断

“GitHub 源”应分成三个不同概念：

1. **仓库发现**：搜索可能包含 Android 应用/模块的仓库。
2. **Release 解析**：读取仓库 Releases、Tags 和资产列表，找到可下载构建。
3. **安装源跟踪**：用户明确收藏某个仓库或发行页，后续定期追踪版本。

它们不能混为一个“GitHub 源地址”。单纯添加 `github.com/owner/repo` 只能追踪一个已知仓库，不能解决全站发现问题。

## 2. GitHub 数据获取

### 2.1 API 使用

优先使用 GitHub REST API：
- Search repositories：按关键词、Topic、语言、更新时间和 Stars 查找候选仓库。
- Get repository：读取描述、默认分支、topics、license、fork 状态等元信息。
- List releases：获取版本、发布时间、prerelease 和 assets。
- Download asset：从上游下载，并记录最终 URL 与重定向信息。
- Rate limit：读取剩余额度，采用 ETag、条件请求、分页和指数退避。

不要把 GitHub Code Search 当成所有项目发现的基础。它有认证要求和单独限额。初期用 Repository Search + Topics + Releases；必要时后续增加代码/README 检索。

### 2.2 配额与覆盖率

当前 GitHub 官方文档说明：未认证 REST API 主限额通常为每 IP 每小时 60 次；认证用户通常 5000 次/小时；Search endpoints 有独立限额，普通搜索未认证最高 10 次/分钟，认证搜索（除代码搜索）最高 30 次/分钟，Code Search 最高 10 次/分钟；单个 Search 请求最多 1000 个结果。限额可能随身份类型和平台策略变化，运行时以响应头和 `/rate_limit` 为准。

因此：
- 不承诺完整遍历 GitHub。
- 采用精心设计的 Query 集合和增量扫描。
- 限制每个仓库的 API 请求数；能从 Release 列表批量获取的信息不重复查询。
- 用户 Token 只用于该用户的即时请求，不进入公共 CI 产物。
- 公共索引 CI 使用专用 GitHub App 或只读 PAT Secret；不得提交 Token。
- 遇到 403/429 尊重 `Retry-After` / `X-RateLimit-Reset`，不切换代理规避限流。

## 3. 发现 Query 体系

建议分类 Query 文件：

- `android-apps.yml`：`topic:android`、`topic:android-application`、README/描述关键词、Kotlin/Java、Gradle 等。
- `foss-android.yml`：FOSS、privacy、open-source、F-Droid、license 相关关键词。
- `android-release-apk.yml`：仓库近期有 Release、Release asset 名称可能含 apk/apks 等。
- `kernelsu-modules.yml`：KernelSU module / `module.prop` / KernelSU topic。
- `magisk-modules.yml`：Magisk module / module template / JSON repo 等。
- `apatch-modules.yml`：APatch module 关键词。

Query 需要记录：唯一 ID、表达式、平台、启用状态、执行频率、最近执行时间、分页游标、结果去重键和失败次数。

## 4. 候选分级

| 等级 | 含义 | UI 呈现 | 自动安装 |
|---|---|---|---|
| Discovered | 搜索命中，尚未完成验证 | 候选 | 禁止 |
| Parsed | 已解析仓库与 Release 信息 | 可查看 | 禁止 |
| Verified Metadata | 安装包元数据可解析、哈希可获得 | 可下载并二次校验 | 仍需确认 |
| Trusted Source | 用户信任或项目明确签名/归属 | 高可信来源标记 | 按策略允许手动安装 |
| Rejected | 结构异常、签名/哈希问题或风险规则命中 | 隐藏或警告 | 禁止 |

“Verified Metadata”不等于代码安全，也不等于无恶意软件。不要显示绝对安全承诺。

## 5. APK 解析策略

- 从 Release asset 名称、content-type、大小和下载 URL 初筛。
- 对 APK 下载后使用 `aapt2` / `apkanalyzer` /可靠解析库读取 manifest。
- 提取 packageName、versionName、versionCode、minSdk、targetSdk、ABI/split 信息。
- 计算 SHA-256；解析签名证书摘要，记录签名轮换情况。
- 如果一个 Release 有多个变体，全部保留，不把 `arm64-v8a` 和 `universal` 合并成同一个下载项。
- 对 `.apks/.xapk/.apkm` 记录容器类型；不当作普通 APK 传给 PackageInstaller。
- 安装时重新解析，防止索引数据与下载文件不一致。

## 6. 模块 ZIP 解析策略

只读 ZIP 内容，不执行脚本。提取 `module.prop` 与文件清单，检测以下敏感项：

- `system/`：系统文件挂载/覆盖。
- `sepolicy.rule`：SELinux 策略变更。
- `initrc/`、`preinit/`：早期启动注入。
- `post-fs-data.sh`、`service.sh`、`boot-completed.sh`：启动脚本。
- `action.sh`、`uninstall.sh`：用户动作或卸载动作。
- ELF 二进制、动态库、可疑下载器或高权限持久化行为。

解析结果应显示模块声称的最低 KernelSU/Magisk/APatch 版本、API 等要求；如果项目未提供，显示“未声明”，不要自行推断兼容。

## 7. 多源 Provider

统一接口：

```text
SourceProvider
  ├── capabilities()
  ├── search(query, cursor)
  ├── getRepository(ref)
  ├── listReleases(ref, options)
  ├── resolveAsset(ref)
  └── rateLimitState()
```

平台适配：
- `GitHubProvider`
- `GitLabProvider`
- `CodebergProvider`（底层可能使用 Gitea API）
- `StaticJsonProvider`
- `DirectUrlProvider`
- `ObtainiumDirectoryProvider`（仅作为可选目录导入来源）
- `MagiskAltRepoProvider`
- `KernelSURepoProvider`
- `APatchRepoProvider`

对于源格式变更，适配器必须版本化并在解析失败时保留原始响应摘要供诊断。

## 8. 索引流水线

```mermaid
flowchart LR
  Q[Query Set] --> S[Search Scheduler]
  S --> R[Repository Candidates]
  R --> M[Repository Metadata]
  M --> L[Release Assets]
  L --> P[APK / Module Parser]
  P --> D[Dedup + Provenance]
  D --> V[Validation Rules]
  V --> O[Versioned Catalog]
  O --> C[Checksums + Build Report]
  C --> PUB[GitHub Pages / Releases]
```

### 8.1 增量更新

- Repository ID 是 GitHub 仓库稳定身份；`owner/name` 可改变，因此记录重命名 URL。
- Release ID 优先于 Tag 名作为版本记录主键。
- 记录 `ETag`、`Last-Modified`、`updated_at`、最后扫描时间。
- 新索引构建采用临时目录，完成 schema 校验、大小检查和 checksum 后原子发布。
- 发布失败保留上一版本；客户端只接受已验证 manifest。

## 9. 去重

### Android 应用
1. 优先按 `packageName` 合并同一应用的候选来源。
2. 同包名不同签名证书视为冲突/不同发行渠道，不能无条件合并。
3. 同一个 `repoId` 或规范化仓库 URL 的多个产品 flavor 允许作为变体存在。
4. 无包名记录使用 `source + repo + asset` 组合键，并标注未识别。

### 模块
1. 优先按模块 `id` 合并。
2. 同 ID、不同作者/仓库/签名或脚本内容变化时显示来源冲突。
3. 不同模块 ID 即使名称相同也不合并。

## 10. 用户自定义源

- 必须明确区分 `search query`、`repository`、`release page`、`static index` 和 `direct asset URL`。
- 私有源 Token 保存在设备安全存储；不能出现在公开索引、日志、剪贴板导出或崩溃报告中。
- 自定义 JSON 必须通过 schema 校验并设定最大响应体积。
- 源优先级只能决定展示顺序，不能绕过安全验证。
