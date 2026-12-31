# 10 — 开发路线与里程碑

> **执行顺序（编号不变）：** M0 → M2 → M4 → M3 → M1 → M5 → M6 → M7。先交付不依赖 Hook 的可见成果。
> **首版范围：** 只做 GitHub 来源和 Android 应用。1.2.0 起增加 IzzyOnDroid 和 F-Droid 两个可选源。

## 完成状态（2027-01-01，v1.3.0）

各里程碑的主体目标已完成，下表同时列出未做的条目。

| 里程碑 | 状态 | 遗留项 |
|---|---|---|
| M0 设计冻结 | 完成 | 未单独归档设备诊断 |
| M1 Bridge POC | 完成 | 跨启动异常熔断未实现 |
| M2 Indexer | 完成 | 见 `indexer/README.md` 的“尚未实现” |
| M3 Core | 完成 | 无守护服务，未使用 `service.sh` |
| M4 稳定聚合 | 完成 | 无 |
| M5 深度 Hook | 仅目录地址重定向（DexKit 按内容定位） | 匹配不唯一时的跳过行为未实机复验 |
| M6 模块目录 | 完成（线上目录、设备端预检、确认安装） | 预检不比对 KernelSU/Android 版本要求；目录只收 GitHub 来源 |
| M7 稳定发布 | 完成 | Core 与 Bridge 目前同版本号、同一个 Release 发布 |

## M0：设计冻结与环境盘点

**目标：** 形成可以开始编码的接口与安全基线。

交付：
- 项目仓库、目录骨架、LICENSE/NOTICE 策略。
- Core/Bridge/Indexer 模块边界。
- AppRecord、ModuleRecord、SourceRecord、IPC schema。
- S25 Ultra 环境诊断归档。
- Orion 当前 release APK 的版本、签名、DEX 指纹和方法签名档案。

验收：所有未验证 Hook/IPC/权限假设都有明确 POC 任务，不能写成已支持。

## M1：LSPosed Bridge 最小 POC

**目标：** 先证明“不修改 Orion APK，也能识别并安全 Hook Orion”。

步骤：
1. 建立最小 Kotlin LSPosed 模块，使用 Modern Xposed API 102。
2. LSPosed Manager 只勾选 `com.orion.store`。
3. 目标进程加载后记录 package、classloader、版本和进程信息。
4. 加入只读 Hook 探针，不改变应用返回值。
5. 建立 disable flag、异常熔断和脱敏日志。

验收：Orion 可正常启动；Bridge 只在目标作用域运行；禁用 Bridge 后无残留影响。

## M2：Indexer MVP

**目标：** 从 GitHub 找到项目并正确解析 Release。

步骤：
1. 写 Query 配置和 GitHub Provider。
2. 实现 Repository Search 分页、速率限制和游标持久化。
3. 获取仓库和 Release 元数据。
4. 识别 APK/ZIP assets。
5. 输出候选 `AppRecord` 和 `ModuleRecord`。
6. 生成 catalog schema、校验报告和 SHA-256 manifest。

验收：可重复运行、增量扫描；限流时不会死循环；搜索不宣称全覆盖。

## M3：KernelSU Core MVP

**目标：** 完成可安装、可卸载的 Root 模块和独立 WebUI。

步骤：
1. 实现 module.prop、customize.sh、service.sh、action.sh、uninstall.sh。
2. 编译 ARM64 `orionctl`。
3. WebUI 接入 KernelSU JavaScript API。
4. 实现本地索引同步、搜索、下载和 SHA-256 校验。
5. 增加诊断、日志、停用/卸载清理。

验收：不安装 Orion、LSPosed 也能完成 Core 的基础搜索与下载；不改 `/system`；SELinux 保持 Enforcing。

## M4：Orion 稳定聚合

**目标：** 在不 Hook 的情况下把扩展记录以 Orion 可读的方式提供给用户。

步骤：
1. 对当前 Orion `StoreConfig` 和 `AppItem` 构建 fixture。
2. 实现官方目录读取与来源归因保留。
3. 实现 Expansion 记录到 Orion 格式映射。
4. 输出 `config.json` / `apps.json`，供 Developer Config 使用。
5. 增加官方数据更新失败、schema 变化和去重报告。

验收：用户手动配置一次后可获取合并目录；无法访问 Expansion 时，用户关闭 Developer Config 即可恢复官方源（Orion 不会自动回退）；不冒充 Orion 官方审核。

## M5：Orion 深度 Hook Beta

**目标：** 将聚合目录注入 Orion 原生数据链。

前置条件：M1、M4 均通过。

步骤：
1. 对指定 Orion APK 反编译并记录准确方法签名。
2. 找到最小稳定的模型边界。
3. Hook 只读数据注入，并由 Bridge 读取缓存。
4. 做启动、搜索、分类、详情、更新、下载完整回归。
5. 增加版本 profile 和失配禁用。

验收：支持版本上注入正常；不支持版本不崩溃、不阻断原目录；每个版本有测试证据。

## M6：Root 模块目录

**目标：** 统一 KernelSU / Magisk / APatch 模块索引与管理。

步骤：
1. 适配 Magisk Alt Repo JSON v1/v2。
2. 设计 KernelSU/APatch 来源 Provider。
3. 解析 module.prop 与安装脚本清单。
4. 实现兼容性检查、风险提示和安装计划。
5. 增加停用、卸载和回滚。

验收：安装前必须验证 ZIP、显示文件改动范围并获得用户确认。

## M7：稳定发布

**目标：** 三组件独立发布并有清晰回滚路径。

交付：Core ZIP、Bridge APK、公共 Catalog、Checksums、测试矩阵、用户文档和变更记录。

## 第一阶段实际开工顺序

按顺序完成，不要同时开发：

1. Indexer 最小链路：GitHub Search → Release → Candidate JSON。
2. 聚合器：输出 Orion 可读的 `config.json` / `apps.json`，在 Developer Config 中实机验证。
3. KernelSU 模块骨架和 `orionctl diagnostics`。

Bridge observe-only POC 在上述完成后进行。
