# 01 — 产品需求与功能范围

## 1. 用户问题

Orion Store 具有原生应用体验和下载/安装工作流，但公共目录依赖 Orion-Data 的人工维护记录。GitHub 上存在项目不代表它会自动进入 Orion 公共商店。另有一些项目只发布 Release、APK 或模块 ZIP，没有加入现成目录。因此项目需要把“发现项目”和“安装管理”拆开：先从多来源建立可检索索引，再把可信、可安装的条目交给管理流程。

## 2. 用户与场景

### 2.1 普通 Root 用户
- 搜索 Android 开源应用、更新和模块。
- 查看项目主页、许可证、Release、作者、更新日期、包名、架构及哈希。
- 选择下载版本，确认签名/哈希和安装方式。
- 查看已安装应用及可用更新。

### 2.2 高级用户
- 添加 GitHub/GitLab/Codeberg 仓库、发行页或 JSON 索引源。
- 添加私有仓库 Token，按仓库/主机范围授权。
- 自定义筛选条件、架构偏好、预发行通道和忽略规则。
- 导入/导出来源和跟踪列表。

### 2.3 Orion 用户
- 通过聚合配置把 Orion 官方目录与扩展发现目录合并。
- 在原版 Orion 的数据/列表区域看到扩展记录（稳定聚合路径或已验证 Hook 路径）。
- 若 Bridge 不可用，Orion 官方功能仍按原方式工作，Core 仍可在 WebUI 中独立使用。

### 2.4 Root 模块用户
- 浏览 KernelSU、Magisk、APatch 模块。
- 阅读模块说明、更新日志、兼容要求、安装脚本范围和权限声明。
- 安装、更新、停用、卸载和回滚模块。
- 安装前检查冲突、最低管理器/内核要求、是否需要 metamodule、重启要求。

## 3. 功能分级

| 优先级 | 功能 | 首个可交付版本 |
|---|---|---|
| P0 | KernelSU ZIP 安装/卸载/状态检测 | Core MVP |
| P0 | KernelSU WebUI：状态、日志、源配置、手动刷新 | Core MVP |
| P0 | GitHub 仓库搜索（候选发现） | Index MVP |
| P0 | GitHub Releases 与 APK/ZIP 资产识别 | Index MVP |
| P0 | SHA-256 下载后校验 | Core MVP |
| P0 | 来源、版本、包名/模块 ID 元数据展示 | Core MVP |
| P0 | Orion Developer Config 聚合器 | Integration MVP |
| P1 | GitLab / Codeberg / 自定义 JSON 源 | v0.2 |
| P1 | 已安装 Android 应用更新匹配 | v0.2 |
| P1 | LSPosed Bridge：模块加载与目标进程检测 | Bridge POC |
| P1 | Orion 目录模型运行时合并 | Bridge Beta |
| P1 | Magisk / KernelSU / APatch 模块适配 | v0.3 |
| P2 | 多设备配置同步、收藏、标签 | 后续 |
| P2 | 自动更新策略和定时更新 | 后续，默认关闭 |
| P2 | 社区提交和审核后台 | 后续 |

## 4. 功能细节

### 4.1 发现
- 搜索关键词、Topic、语言、仓库描述和更新时间。
- 过滤 Android 相关项目、最近有 Release 的项目、有 APK/模块包的项目。
- 搜索结果先标记为“候选”，不能直接等同于已验证应用。
- 每个条目必须显示发现渠道和最后验证时间。
- 支持按名称、更新时间、Stars、下载数（上游提供时）排序。

### 4.2 APK 解析
- 从 Release asset 中识别 `.apk`、`.apks`、`.xapk`、`.apkm` 和允许的压缩包。
- 能解析时提取包名、versionName、versionCode、minSdk、targetSdk、ABI、签名证书 SHA-256。
- Bundle 类文件不应伪装成单 APK；安装流程需按格式调用对应解析/安装器。
- 对无法解析的文件明确显示“未解析”，不伪造架构/版本字段。

### 4.3 模块解析
- 识别模块 ZIP 中 `module.prop`、更新元数据、脚本与文件清单。
- 提取 `id`、`name`、`version`、`versionCode`、`author`、`description`、支持平台和安装脚本特征。
- 安装前扫描是否包含 `system/`、`initrc/`、`sepolicy.rule`、`post-fs-data.sh`、`service.sh`、`action.sh` 等高影响内容。
- 只有兼容性和风险提示全部通过后，才允许用户主动确认刷入。

### 4.4 安装与更新
- Android 应用安装优先使用系统 PackageInstaller；Root 静默安装作为明确授权后的可选路径。
- 安装前比对现有包的包名与签名；签名不一致必须阻止覆盖并解释原因。
- 模块安装通过对应 Root 管理器兼容接口或可审计命令执行；保留原 ZIP 和安装记录。
- 自动更新默认关闭；自动下载与自动安装分离，自动安装必须按用户策略、白名单和安全等级控制。
- 每次安装写入事务记录：开始、校验、安装结果、重启需求和回滚文件位置。

### 4.5 来源管理
- 来源可启用/停用、排序、测试连通性、设置刷新周期和凭据。
- 支持来源类型：GitHub Repository、GitHub Search Query、GitHub Release、GitLab Project、Codeberg/Forgejo、静态 JSON、手动直链。
- 来源必须可追溯，不能把多个上游的下载地址合并后丢失原始 URL。

## 5. 非功能需求

| 类别 | 要求 |
|---|---|
| 安全 | 未验证文件不得静默安装；敏感操作逐次或按明确策略授权 |
| 稳定性 | Bridge 崩溃不影响 Orion；索引器失败不破坏上次可用数据 |
| 性能 | 首屏只读缓存；网络索引不在主线程执行；模块启动不做全量 GitHub 搜索 |
| 能耗 | 默认无常驻高频轮询；定时索引在云端执行，设备端按需同步 |
| 网络 | 支持 ETag、If-Modified-Since、退避和断点续传 |
| 兼容 | ARM64 优先；检测 Root / Zygisk / LSPosed / Android API 实际版本 |
| 可维护 | Hook 适配按 Orion build 指纹版本化；外部数据 schema 版本化 |
| 隐私 | Token 本地加密保存，不上传到公共索引；日志过滤 Token、私有 URL 和个人路径 |

## 6. 验收标准（MVP）

1. KernelSU Manager 能正确识别并安装/停用/卸载模块。
2. 模块不修改 `/system`，不要求 metamodule，不调整全局 SELinux 模式。
3. WebUI 能查看 Core 版本、设备诊断、日志和源列表。
4. GitHub 索引任务能够搜索候选仓库、解析 Release assets，并输出有 schema 版本的 JSON。
5. 下载后 SHA-256 匹配才进入安装准备状态；校验失败文件被隔离。
6. Orion 聚合配置能读取官方数据并合并扩展数据；重复条目按规则去重，归因字段保留。
7. Bridge 未启用/Hook 不匹配时，Orion 仍能正常启动且不被强制关闭。
8. 用户能完全不安装 Orion，仅使用 KernelSU WebUI 完成搜索、下载和模块管理的基础流程。
