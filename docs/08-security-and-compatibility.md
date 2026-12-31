# 08 — 安全、权限与兼容性

## 1. 安全原则

1. **Root 是高风险能力**：任何安装、卸载、系统文件写入都要有明确用户授权与可审计记录。
2. **不把仓库元数据当成可信命令**：README、JSON、Release 文本、文件名都是不可信输入。
3. **下载与安装分阶段**：下载成功不代表可以安装；必须重新校验哈希、文件格式、包名/模块 ID 和目标兼容性。
4. **Bridge 最小权限**：只作用于 Orion；不全局 Hook；不向 Orion 进程暴露任意 Root Shell。
5. **默认不修改系统**：不写 `/system`，不关闭 SELinux，不安装无关系统服务。
6. **保留回滚能力**：Core 更新可停用/卸载；安装记录可查；模块 ZIP 和 APK 安装日志保留足够信息用于恢复。

## 2. APK 安全检查

安装前检查：
- SHA-256 与索引记录/用户提供摘要是否一致。
- APK 是否可解析，包名、版本、ABI 是否符合目标设备。
- 当前安装包签名证书与候选签名是否兼容。
- 是否降级安装；是否需要用户显式允许 downgrade。
- 是否是 split APK / bundle，是否需要 bundle 安装器。
- 文件大小、压缩比和 ZIP 条目数量是否超过限制。

签名变化、包名变化、哈希不匹配、文件解析失败均不得自动安装。VirusTotal 等扫描服务只能作为额外信号，不得作为安全保证。

## 3. Root 模块安全检查

安装前静态检查 ZIP：
- 路径遍历（`../`）、绝对路径、符号链接逃逸。
- ZIP Bomb、超大压缩比和超大解压体积。
- 可执行文件、脚本和权限位。
- `system/`、`initrc/`、`preinit/`、`sepolicy.rule` 等高影响目录/文件。
- 脚本中的远程下载、执行、删除、属性修改、SELinux 改动等行为。
- 模块 ID 与已安装模块冲突、依赖关系和框架兼容条件。

静态扫描不能证明模块安全。界面必须显示脚本清单、影响范围、来源和哈希。高风险模块首次安装前要求二次确认。

## 4. Token 与凭据

- GitHub Token 不得写入 Git 仓库、公共索引、模块描述或日志。
- Bridge APK 中使用 Android Keystore 加密凭据；Core 侧只保存受限引用或加密 blob。
- 用户导出配置时默认排除 Token。
- 日志脱敏 `Authorization`、`PRIVATE-TOKEN`、访问令牌 URL 参数和私有仓库地址。
- 建议用户使用最小权限、细粒度、只读 Token；不要求 classic PAT 的宽泛 scope。

## 5. SELinux 和文件权限

- 保持 SELinux Enforcing。
- 不通过全局 `setenforce 0` 解决 IPC 或文件访问问题。
- Core 数据目录采用最小文件权限；不能为了让 Orion 直接读取而把整个 `/data/adb/modules/.../data` 设为 world-readable。
- Bridge 通过受控 Service/IPC 获取必要数据。
- 如果确实需要 `sepolicy.rule`，必须给出具体 AVC 日志、最小 allow 规则、设备范围和回滚方式；默认无此文件。

## 6. Zygisk / LSPosed 兼容性

用户当前截图显示：KernelSU LKM 正常运行、Zygisk Next 1.5.3、LSPosed 2.2.3、SELinux Enforcing。此为开发设备基线，不代表其他设备同样兼容。

启动诊断必须获取：
- `ro.build.version.sdk` / Android release。
- `ro.product.cpu.abi`、`ro.product.cpu.abilist`。
- KernelSU Manager 版本及可读取的 Kernel UAPI 信息。
- Zygisk Next 版本和启用状态。
- LSPosed 框架版本和模块加载状态。
- SELinux 模式。
- Orion APK 版本、签名摘要和 DEX 指纹。

Zygisk Next 1.5.4 在 2026-12-29 发布说明中提高了 KernelSU 内核 UAPI 最低要求（UAPI 7+ / KernelSU 3.3.2+），因此不能仅凭 KernelSU Manager 显示的 `32687-5` 判断可升级。用户当前 1.5.3 环境先保持不变，升级前读取实际内核 UAPI 并核对官方要求。

## 7. Hook 安全策略

- 默认 Hook feature flag 关闭，Bridge 首次启动仅收集兼容性信息。
- 必须匹配 Orion build profile，任一关键字段不匹配即禁用。
- Hook 安装异常不允许阻断主线程或无限重试。
- Hook 逻辑必须有超时和熔断；连续失败后本次进程生命周期停止尝试。
- 不 Hook 支付、登录、广告、用户凭据、隐私数据等与目录扩展无关的功能。
- 不修改 Orion 的许可证、付费、广告和用户数据策略。
- Hook 只修改内存行为，禁用模块并重启 Orion 后恢复原行为。

## 8. 合规和来源归因

- Orion Store / Orion-Data 的代码与数据许可分别确认，遵守 GPL-3.0、NOTICE、归因与再分发义务。
- 不把其他开源项目的目录、图标、说明或截图作为自己原创内容。
- 每条记录保存来源 URL、许可证、作者/组织、最后检查时间。
- 对用户提交项目提供下架/更正渠道。
- 不在项目名称、应用图标或宣传文案中制造官方合作印象。
