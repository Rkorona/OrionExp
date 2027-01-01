# Changelog

## 1.5.0

- 新增 LSPosed 官方模块仓库源，在 Bridge 中单独开关（默认关闭），重启 Orion 后生效。不限星数，预发布版和 debug 版有标注。
- 模块目录接入 KernelSU 官方模块仓库，并放宽 GitHub 模块的星数门槛。

## 1.4.0

- Orion 面具页合并显示扩展模块（需要新版 Bridge）。
- 扩展目录的 GitHub 和 F-Droid 条目按内容归入官方分类，不再全部是 Utility。
- 应用目录和模块目录不再过滤 ReVanced/Morphe 类补丁项目。

## 1.3.0

- Core 新增线上模块目录：同步、搜索、下载校验，查看脚本与系统改动后确认安装。
- 模块目录每日发布，排除补丁类和两年未更新的项目。目录不做安全审核。

## 1.2.0

- 目录新增 IzzyOnDroid 和 F-Droid 两个可选源，在 Bridge 中分别开关（默认关闭），重启 Orion 后生效。
- 新源应用只提供最新版本，不支持选择历史版本。

## 1.1.0

- Bridge 改用 DexKit 按内容定位 Orion 的目录地址，不再绑定 3.5.9；匹配结果不唯一时不改动。

## 1.0.0

- 首个正式版本：Core 1.0.0、Bridge 1.0.0（仅支持 Orion 3.5.9）。
- 扩展目录提取应用图标和截图，扩大 Android 项目搜索范围。
- 新增 `apps-nodebug.json` 与 Bridge 设置界面（隐藏调试版、自定义地址、详细日志）。
- 聚合器不再追加 ReVanced 类补丁项目。
- 新增 GPL-3.0 许可、签名发布脚本、SHA-256 校验和与 CI。

## Unreleased — M6 Root 模块目录（已完成基础闭环）

- Indexer 新增只读模块 ZIP 解析器（`module.prop`、SHA-256、安装/启动脚本、`system/` 覆盖、`sepolicy.rule`、`initrc/`/`preinit/`、`zygisk/`、ELF、Zip Slip 防护）与兼容性评估（`requiresUserConfirmation: true`）。
- Indexer 新增 Magisk Alt Repo JSON v1/v2 适配器、KernelSU/APatch 模块规范化及 `moduleId` 冲突检测（标记 `source_conflict`）；`indexer` 全量单测 31/31 通过。
- `orionctl` 新增 `modules` 与 `module-disable` / `module-enable` / `module-remove` / `module-rollback`（基于标准 `disable`/`remove` 标记文件，不执行脚本、不改 `/system`、可回滚、记录日志）；`orionctl` 单测 10/10 通过。
- WebUI 新增已安装模块列表与二次确认的停用/启用/卸载/回滚入口，模块升级至 `v0.3.0`（`versionCode=3`）。
- 实机验证（SM-S9380，Android 17 / API 37，KernelSU `samsung-v2.2`）：模块列表读取、停用/卸载标记切换、回滚恢复与日志记录均正常。
- 后续扩展项：接入线上公共 `modules.json` 定时发布与 WebUI 远程模块 ZIP 下载前预检。

## Unreleased — M3 KernelSU Core MVP（已完成）

- `orionctl` 新增 `status`、`sync`、`search [--hex]`、`download`（断点续传 + SHA-256 校验）、`logs`、`clean`；`cargo test` 8/8 通过。
- WebUI（React + TypeScript + Vite）接入 `kernelsu` JS API，提供索引同步、搜索、下载、诊断、日志与数据清理；`core/build.sh` 自动构建并打入 `webroot/`。
- 模块升级至 `v0.2.0`（`versionCode=2`）；`.gitignore` 忽略 `webui/node_modules/` 与 `core/module/webroot/`。
- 实机验证（SM-S9380，Android 17 / API 37，KernelSU `samsung-v2.2`，SELinux `Enforcing`）：
  - 同步索引正常（本地索引 269 个应用）。
  - 搜索 `Pi-Remote` 正常命中并显示风险提示。
  - 下载 `965063514-Pi-Remote-v2.5.4-android-debug.apk` 成功，SHA-256 校验通过。
  - 诊断与日志输出正常（`sync ok`、`download ... ok`）。

## Unreleased — M5 目录重定向（已完成）

- Bridge 在 Orion 3.5.9（60）上把首个 apps.json 镜像替换为扩展目录；版本或列表内容不符时不改动，且界面对不受支持的 Orion 版本给出提示。
- 单元测试：`CatalogRedirectTest` 3/3 通过（仅替换首项、不支持版本不读取反射字段、列表异常保持不变）。
- 实机验证：日志为 `catalog redirect applied`，应用页显示 2237（与线上 Android 条目数一致），Orion 启动正常。
- 实机回归：分类、详情、更新检查、下载均正常。
- 实机回退验证：临时将扩展地址替换为无效域名后重启 Orion，应用页回退显示官方目录 2137（未崩溃）；随后已装回正式版 Bridge APK。
- 待后续复验：不支持版本的实机跳过行为（目前仅由单元测试覆盖，待 Orion 新版本发布后复验）。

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
