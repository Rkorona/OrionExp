# ADR-0002：KernelSU Core 与 LSPosed Bridge 分离

- 状态：Accepted
- 日期：2026-12-31

## 决策

KernelSU Core 负责 Root 能力、索引缓存、下载校验和独立 WebUI；LSPosed Bridge 只负责 Orion 进程内的 Hook 与数据适配。Bridge 不承载索引爬虫和安装业务。

## 原因

- Core 可以脱离 Orion 独立运行。
- Hook 失败不影响 Root 核心。
- Root、IPC 和 UI 可以分别测试。

## 代价

- 需要维护协议版本与两个发布产物。
- Bridge 与 Core 间通信必须有严格权限边界。
