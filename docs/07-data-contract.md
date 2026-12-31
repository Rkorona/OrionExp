# 07 — 数据契约

## 1. 版本化原则

所有公共索引和 IPC 都必须包含 schema/protocol 版本。字段采用“缺失即未知”，不使用虚构默认值填补解析失败的信息。未识别字段必须保留在原始来源摘要或扩展字段中，但不允许把任意 JSON 直接传递给 Root 命令。

推荐公共数据根结构：

```json
{
  "schemaVersion": 1,
  "catalogVersion": "2026.12.31.1",
  "generatedAt": "2026-12-31T00:00:00Z",
  "sources": [],
  "apps": [],
  "modules": [],
  "manifest": {
    "appCount": 0,
    "moduleCount": 0,
    "sha256": "..."
  }
}
```

## 2. AppRecord

必须字段：
- `id`：稳定唯一 ID。
- `name`：显示名称。
- `kind`：`android_app`、`android_tv_app` 或 `desktop_app` 等明确类型。
- `source`：来源 ID、平台、仓库 URL 和原始条目 URL。
- `updatedAt`：索引记录更新时间。

可选字段：description、icon、license、packageName、version、releaseTag、releaseUrl、assets、screenshots、topics、stars、downloadCount、minSdk、targetSdk、abis、signerSha256、trustLevel、verification。

完整例子见 `schemas/app-record.example.json`。

## 3. ModuleRecord

必须字段：
- `id`：索引内部稳定 ID。
- `moduleId`：`module.prop` 中声明的 ID（如可解析）。
- `name`、`source`、`latestRelease`。

可选字段：framework（`kernelsu` / `magisk` / `apatch` / `multi`）、versionCode、minimumRootManager、minimumKernelUapi、requiresZygisk、requiresMetamodule、installScripts、systemOverlayPaths、sepolicyChanges、assets、sha256、riskFlags、provenance。

完整例子见 `schemas/module-record.example.json`。

## 4. AssetRecord

```json
{
  "id": "asset:github:123456789",
  "name": "app-arm64-v8a.apk",
  "url": "https://github.com/example/project/releases/download/v1/app-arm64-v8a.apk",
  "contentType": "application/vnd.android.package-archive",
  "size": 12345678,
  "format": "apk",
  "abi": ["arm64-v8a"],
  "sha256": null,
  "verification": "pending"
}
```

`sha256` 为 null 时表示索引构建阶段没有可靠哈希；设备下载后必须自行计算。不能把仓库 README 中未经验证的哈希自动当成下载文件哈希，除非能确认发布来源和签名。

## 5. SourceRecord

来源类型：`github_repo`、`github_search`、`gitlab_project`、`codeberg_repo`、`static_json`、`direct_url`、`magisk_repo`、`kernelsu_repo`、`apatch_repo`、`orion_catalog`。

SourceRecord 应保存：
- `id`、`type`、`name`、`baseUrl`。
- `enabled`、`priority`、`refreshPolicy`。
- `authRef`（只保存密钥引用 ID，不保存 Token 明文）。
- `lastSuccessAt`、`lastErrorAt`、`etag`、`rateLimitResetAt`。
- `termsUrl`、`license`、`attribution`。

## 6. 来源与身份规则

- `packageName` 不等同于仓库 ID；一个仓库可能包含多个应用/构建 flavor。
- `moduleId` 是模块逻辑身份；仓库 URL 可能变化。
- 仓库重命名后保留旧 URL 作为 alias。
- fork 项目记录 forkOf；不自动认为 fork 与上游等价。
- 同包名不同签名或同模块 ID 不同来源，必须展示冲突而不是静默覆盖。
- 展示“官方”标签必须有可验证的依据（上游组织、签名、项目声明或用户信任），不能仅因仓库名相似。

## 7. IPC 协议

请求：
```json
{
  "protocolVersion": 1,
  "requestId": "uuid",
  "operation": "search_catalog",
  "deadlineMs": 5000,
  "payload": { "query": "launcher", "limit": 20 }
}
```

响应：
```json
{
  "protocolVersion": 1,
  "requestId": "uuid",
  "status": "ok",
  "data": { "items": [], "nextCursor": null }
}
```

错误码至少包括：`UNSUPPORTED_PROTOCOL`、`UNAUTHORIZED_CALLER`、`INVALID_ARGUMENT`、`NOT_FOUND`、`RATE_LIMITED`、`NETWORK_ERROR`、`INTEGRITY_FAILURE`、`INCOMPATIBLE_TARGET`、`ROOT_NOT_GRANTED`、`INSTALL_REJECTED`、`INTERNAL_ERROR`。

## 8. Orion 转换格式

Orion 的 `AppItem` 与 `StoreConfig` 属于上游模型，不能作为 Expansion 内部唯一模型。建立 `OrionAppItemMapper` 和 `OrionConfigMapper`，并在 fixtures 中保存各个目标 Orion 版本使用的最小可解析 JSON。

官方 Orion 数据与 Expansion 数据应分别保存来源字段，最终转换时保留 `sourceId` / `sourceUrl` / `attribution` 外部映射。更新 Orion schema 时只改 Mapper，不改索引核心 schema。
