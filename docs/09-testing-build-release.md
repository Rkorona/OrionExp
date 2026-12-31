# 09 — 测试、构建与发布

## 1. 测试分层

### 1.1 Indexer 单元测试
- GitHub Search 响应解析与分页游标。
- Release / asset 解析（prerelease、无资产、多个 APK、重复 Tag）。
- Rate limit 退避、ETag/304 和错误状态。
- APK 文件名推断与真实 APK 元数据提取。
- module.prop 解析、ZIP 路径遍历与 ZIP Bomb 检查。
- 去重、来源归因、fork 和重命名处理。

### 1.2 Core 单元/集成测试
- JSON schema 兼容和损坏缓存恢复。
- 下载断点续传、文件大小限制、SHA-256 错误处理。
- 磁盘空间不足、网络中断、重启后恢复。
- 模块 ZIP 解析不执行脚本。
- 固定命令 allowlist、参数转义和拒绝未知操作。
- 卸载时保留/清理数据策略。

### 1.3 Bridge 测试
- API 102 模块能在 LSPosed 中加载。
- 仅 `com.orion.store` 作用域触发。
- 非目标应用完全不执行 Hook。
- Orion 版本/签名/DEX 指纹不匹配时安全退出。
- observe-only Hook 不改变返回值和异常行为。
- 兼容版本中数据注入成功；不兼容版本原功能正常。
- Hook 异常、IPC 超时、Bridge 未安装时 Orion 不崩溃。

### 1.4 设备验证
- KernelSU 模块首次安装、覆盖升级、停用、启用、卸载。
- 开机、软重启、用户解锁前后行为。
- SELinux Enforcing 下的文件权限与 IPC。
- 低电量、移动网络、弱网和离线缓存。
- Samsung One UI / S25 Ultra 实机回归。

## 2. 当前设备基线采集

首次 POC 前导出诊断：

```sh
getprop ro.build.version.release
getprop ro.build.version.sdk
getprop ro.product.cpu.abi
getprop ro.product.cpu.abilist
uname -a
getenforce
su -c 'ksud -V 2>/dev/null || true'
su -c 'ls -la /data/adb/modules'
```

KernelSU UAPI、ZygiskNext、LSPosed 的状态应优先从对应官方 Manager/诊断接口读取。不要假设所有设备都存在同一 CLI 或同一路径。

## 3. 安装与恢复测试

- 安装 Core 后检查模块目录、模块 ID、脚本权限、WebUI 页面和日志路径。
- 停用模块后确认后台任务停止，系统启动不受影响。
- 卸载模块后确认没有遗留 initrc、system overlay 或全局脚本。
- Bridge APK 升级失败时保留旧版；Bridge 删除后 Orion 应正常启动。
- 将 LSPosed 作用域从 Orion 移除后重启 Orion，确认运行行为恢复。
- 在 Bootloop/安全模式下可以通过 KernelSU Manager 停用模块。

## 4. CI 工作流

### `android-ci.yml`
- Gradle lint、单元测试、API 102 依赖检查、R8 keep 规则检查。
- 输出 Bridge APK 和 mapping/symbol 归档。

### `module-ci.yml`
- ShellCheck（针对可兼容脚本部分）、模块结构检查、ZIP 路径检查。
- Rust fmt、clippy、unit tests，交叉编译 ARM64。
- 验证 ZIP 内 `module.prop`、`webroot/index.html`、二进制 ABI 和版本号。

### `index-discovery.yml`
- 按计划 Query 执行发现任务。
- 读取 GitHub Token Secret。
- 缓存游标和 rate limit 状态。
- 输出候选数据，不直接覆盖当前生产索引。

### `index-validation.yml`
- JSON Schema 校验、重复项检测、资产 URL 可达性检查（低频抽查）。
- 验证来源、license、provenance、文件大小和字段完整性。
- 对重大变更输出差异报告，等待发布流程确认。

### `publish-catalog.yml`
- 生成版本化索引、manifest 和 SHA-256 文件。
- 原子发布到 Pages/Release。
- 记录构建 commit、时间、Query 版本和数据源统计。

## 5. 版本规则

建议三件套独立版本：
- Core：`MAJOR.MINOR.PATCH`。
- Bridge：`MAJOR.MINOR.PATCH`，并声明支持的 Orion Adapter 范围。
- Catalog Schema：整数主版本 + 次版本；不兼容字段变化提高主版本。

Core/Bridge 不要求同版本号；通过 `coreApiMin/coreApiMax` 和 `bridgeProtocolVersion` 明确兼容范围。

## 6. Release 清单

每次正式发布必须包含：
- KernelSU Core ZIP。
- Bridge APK（如本次发布包含 Bridge）。
- SHA-256 校验文件。
- 变更日志和已知问题。
- 测试设备/Android API/KernelSU/ZN/LSPosed 版本矩阵。
- Orion 兼容 Adapter 列表。
- 回滚步骤。

## 7. 版本升级策略

- Core 模块更新不自动更新 Bridge APK，避免一次更新同时改变 Root 服务和 Hook。
- Bridge 更新前检查当前 LSPosed API、作用域和 Orion 版本。
- Catalog schema 新版本必须能被旧 Core 安全拒绝，旧数据保留。
- 不自动升级 KernelSU、ZygiskNext 或 LSPosed；这些属于用户设备底层组件，应独立升级和验证。
