# Changelog

## Unreleased — M5 目录重定向（Beta）

- Bridge 在 Orion 3.5.9（60）上把首个 apps.json 镜像替换为扩展目录；版本或列表内容不符时不改动。
- 实机验证：日志为 `catalog redirect applied`，应用页显示 2237（与线上 Android 条目数一致），Orion 启动正常。
- 待验证：扩展地址失败时回退官方镜像；不支持版本的跳过行为；分类、详情、更新、下载回归。

## Unreleased — M4 Orion 稳定聚合

- 发布前检查官方数据关键字段的覆盖率和类型；不符合时不写文件。
- 输出 `dedupe-report.json`；聚合测试改用裁剪的官方数据样本，并覆盖更新失败场景。
- 线上验证：`Publish catalog` 运行成功（官方 2474，新增 102，去重 68，星数不足 99）。

## Unreleased — M1 Bridge observe-only

- libxposed API 102 模块入口、静态作用域 `com.orion.store`、只读探针与停用开关。
- 构建：Gradle 9.9.3，compileSdk 37.1。
- 实机验证：LSPosed 2.2.3（7982）/ API 102 加载正常，探针读到 Orion 3.5.9（60），Orion 启动正常。
- 实机验证：关闭开关后不安装 Hook（仅记录 disabled），Orion 启动正常。
- 未实现：跨启动异常熔断。

## 0.1.0 — 第一阶段（2026-12-31）

- Indexer：GitHub Search → Release → 候选目录 JSON，含 APK 包名解析与定时发布工作流。
- 聚合器：合并官方与扩展记录，输出 Orion 可读的 `config.json` / `apps.json`。
- KernelSU 模块骨架与 `orionctl diagnostics`。
- 实机验证：Developer Config 加载聚合目录（应用页显示 2220 个应用，与线上 `apps.json` 的 Android 条目数一致），搜索、下载正常。
- 实机验证：模块刷入及 Action 诊断正常（SM-S9380，Android 17 / API 37，KernelSU samsung-v2.2，SELinux Enforcing）。
- 实机验证：关闭 Developer Config 后可恢复官方源。

## 0.1.0-draft — 2026-12-31

- 建立产品需求、系统架构、项目结构与开发路线文档。
- 定义 KernelSU Core / LSPosed Bridge / Index Pipeline 三层架构。
- 定义 Orion Developer Config 聚合与深度 Hook 两条集成路线。
- 增加数据契约示例、安全约束、测试和发布流程。
