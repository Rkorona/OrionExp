# 04 — KernelSU Core、Bridge 与运行时设计

## 1. KernelSU Core 模块

### 1.1 基础形态

采用标准 KernelSU 模块目录结构，模块 ID 发布后不可随意更改。建议工作 ID：`orion_expansion`（最终发布前检查冲突）。模块根目录包括 `module.prop`、`customize.sh`、`service.sh`、`action.sh`、`uninstall.sh` 和 `webroot/index.html`。

本项目不需要修改 `/system` 文件。KernelSU 官方文档说明，metamodule 仅在通过 `system/` 目录执行系统文件 Overlay 时需要；脚本、sepolicy、system.prop 等模块功能不以 metamodule 为前提。因此本设计不依赖 OverlayFS，也不放入 `system/` 目录。若未来出现确实需要系统目录挂载的功能，必须单独 ADR 并重新评估风险。

### 1.2 启动阶段

- `customize.sh`：安装时只做静态检查、架构检查、必要文件权限和目录初始化。
- `service.sh`：KernelSU late_start 阶段运行，默认不启动高频轮询；只读取配置并处理必要任务。
- `boot-completed.sh`：需要系统完全启动后执行的可选轻量任务。
- `action.sh`：用户主动点击时执行诊断、手动刷新或重启本模块 worker。
- `uninstall.sh`：停止本模块任务并处理模块拥有的数据。

所有脚本通过 `MODDIR=${0%/*}` 获取模块目录，不写死路径。KernelSU 官方文档指出模块脚本运行在 BusyBox `ash` Standalone Mode；脚本应避免依赖宿主机 bash 特性。

### 1.3 Core 二进制

第一版使用 Rust 编写 `orionctl`，编译目标优先 `aarch64-linux-android`。职责：

- `diagnostics`：读取设备、KernelSU、ABI、SELinux、可用空间、网络与权限状态。
- `source`：读取来源清单，检查连通性与限流状态。
- `catalog`：读取、验证和查询本地索引。
- `download`：流式下载、断点续传、大小限制、SHA-256 校验。
- `apk inspect`：调用/封装可靠的 Android APK 元数据工具，输出包名、版本、ABI、签名信息。
- `module inspect`：只解析 ZIP 内容，不在扫描阶段执行任何脚本。
- `install`：调用固定安装器流程，先输出检查计划，再执行用户确认的事务。
- `logs`：输出脱敏日志与最近任务记录。

MVP 不要求常驻 daemon。通过 WebUI `exec` 或 Bridge 受控 Service 按需调用 `orionctl`。只有证明需要长连接、队列或实时 IPC 后，才设计常驻服务。

## 2. KernelSU WebUI

- 入口固定为 `webroot/index.html`。
- 前端采用 TypeScript + Vite + React。
- 可使用 KernelSU 官方 `kernelsu` JS 包调用 Manager 暴露的接口，例如 `exec`；所有命令必须使用固定参数模板。
- WebView 不是普通浏览器：需要检测 KernelSU JS API 可用性，提供错误状态和只读降级页面。
- 不能把 Token 明文写入 localStorage；长期配置应写入 Core 配置文件，并由 Root 端控制文件权限。
- UI 采用 Material 3 Expressive 的视觉语言：动态色彩可选、圆角层级、轻量动效、信息分区清晰；避免为动画牺牲低端机性能。

## 3. Bridge APK

### 3.1 定位

Bridge APK 同时是 LSPosed 模块包和受控的本地管理/服务宿主。用户安装后在 LSPosed Manager 中仅勾选 Orion Store 作用域。Bridge 不修改原版 APK 文件，也不要求重签 Orion。

### 3.2 技术栈

- Kotlin + Android Gradle Plugin。
- `io.github.libxposed:api:102.0.0`（compileOnly；以当前 API 仓库示例为准，发布时锁定具体稳定版本）。
- `io.github.libxposed:service:102.0.1` 可用于框架与模块应用之间的服务通信；若目标进程与模块 APK 的业务 RPC 不能由其直接满足，则使用自己的 Binder/AIDL 服务。
- Compose UI 只承载 Bridge 设置、诊断和授权说明；不重复实现整个商店。

### 3.3 Hook 约束

- 仅在 `com.orion.store` 包中执行。
- 先检查 Orion 版本、build fingerprint / versionCode、类加载器和目标方法签名。
- 每个 Orion 版本通过独立 `OrionAdapter` 描述目标类、方法和字段映射。
- 不允许对所有版本使用宽泛反射扫描并自动 Hook 猜测方法。
- Hook 回调不得做网络请求、磁盘全量扫描、ZIP 解压或 Root 命令。
- Hook 只修改可验证的数据模型或调用 `BridgeRepository` 获取已缓存数据。
- `before` / `after` 回调必须避免递归和二次调用；对未知返回结构原样放行。
- Hook 每个关键点都可单独 feature flag 关闭。

### 3.4 首选 Hook 方向

源码检视找到的候选入口包括：
- `com.orion.store.data.Repository.loadCatalog(...)`
- `Repository.loadCatalogFromHosts(...)`
- 目录数据由 `CatalogProcessor` 后续处理的路径。

**这些是源码候选，不是已验证的稳定 API。** Orion release 版启用了混淆，以上名称在 APK 中大概率不存在（见 06 第 3.1 节）。 `loadCatalog` 是 Kotlin `suspend` 函数，编译后的 JVM 方法会包含 Continuation 参数，返回/恢复流程不同于普通同步函数。正式 Hook 前必须：

1. 下载指定 Orion APK，确认版本、签名和 DEX。
2. 用 JADX / baksmali 检查真实方法签名、访问级别、重载和调用栈。
3. 建立对应版本 fixture 和签名快照。
4. 先做只记录日志、不改变行为的 Hook POC。
5. 再做只读数据注入测试。
6. 最后才开放 UI 展示与安装跳转。

若 Repository 层 Hook 不稳定，应寻找处理后 `AppItem` / `CatalogLoad` 的更稳定边界；不要直接 Hook Compose UI 或每个卡片组件。

## 4. Bridge 与 Core 的通信安全

### 4.1 操作模型

Bridge 只能请求明确定义的操作，例如：

- `get_status`
- `get_catalog_snapshot`
- `search_catalog`
- `get_release_detail`
- `prepare_download`
- `verify_download`
- `get_diagnostics`

Root 安装操作必须走单独的确认流程：`create_install_plan` → UI 展示来源/哈希/权限影响 → 用户确认 → `execute_install_plan`。

严禁提供 `exec_shell(command: String)` 这种任意 Shell 接口。

### 4.2 IPC 候选

- 首先评估 Modern Xposed 的 `libxposed/service` 是否覆盖模块 app 与 Hook 进程所需通信。
- 若使用自定义 Binder Service：Service 必须 exported 范围最小化，接口有固定 AIDL 方法，不返回任意文件描述符；每次请求校验 Binder calling UID、包名、用户 ID 和操作 allowlist。
- Root 命令只能由 Bridge APK 的受控 Root Adapter 调用；KernelSU 权限需要用户明确授予。
- 如果改用 Unix Domain Socket，必须实现 peer credential 校验，并实测 SELinux 域访问；未通过测试前不得仅靠 chmod 0666 暴露 socket。

### 4.3 请求协议

请求至少包含：`protocolVersion`、`requestId`、`operation`、`payload`、`deadlineMs`。响应至少包含：`protocolVersion`、`requestId`、`status`、`data` 或 `errorCode`、`message`。所有字符串和数组都设置长度上限，防止超大请求/响应拖垮目标应用。

## 5. Root 授权与执行

- Root 授权对象优先是 Bridge APK 包，而不是 Orion Store。
- Orion 进程不能因为 Hook 处于 Root 环境就自动继承 Root 权限。
- Bridge service 只开放固定操作；每次刷入/卸载模块都要确认。
- 不允许远程索引响应直接成为 Shell 命令、文件路径或安装参数。
- Root Service 在执行安装前重新校验下载文件的 SHA-256、ZIP 结构和目标路径，不信任 UI 传入的校验结果。

## 6. Direct Boot 与存储

若 Bridge Service 使用 libxposed Service 的 Direct Boot 能力，Application 初始化和回调不得假设用户已解锁；首启解锁前数据使用 Device Protected Storage，用户凭据和 Token 延后加载。Core 的公共索引缓存与用户私有凭据分开存储。
