# 03 — 项目结构

以下是目标结构。第一阶段可以先建立全部目录与 README/接口占位，按里程碑逐步实现；不要为了“目录完整”而提前写空壳服务。

```text
OrionExpansion/
├── README.md
├── LICENSE
├── NOTICE
├── CHANGELOG.md
├── CONTRIBUTING.md
├── SECURITY.md
├── .editorconfig
├── .gitignore
├── .github/
│   ├── ISSUE_TEMPLATE/
│   ├── workflows/
│   │   ├── android-ci.yml
│   │   ├── module-ci.yml
│   │   ├── index-discovery.yml
│   │   ├── index-validation.yml
│   │   ├── publish-catalog.yml
│   │   └── release.yml
│   └── dependabot.yml
│
├── docs/
│   ├── 01-product-requirements.md
│   ├── 02-architecture.md
│   ├── 03-project-structure.md
│   ├── 04-runtime-and-module-design.md
│   ├── 05-indexing-and-sources.md
│   ├── 06-orion-integration.md
│   ├── 07-data-contract.md
│   ├── 08-security-and-compatibility.md
│   ├── 09-testing-build-release.md
│   ├── 10-roadmap.md
│   └── adr/
│       ├── README.md
│       ├── 0001-no-apk-repackaging.md
│       ├── 0002-core-and-bridge-separation.md
│       ├── 0003-static-index-first.md
│       └── 0004-orion-config-before-runtime-hook.md
│
├── core/                         # KernelSU Core module source
│   ├── module/
│   │   ├── module.prop
│   │   ├── customize.sh
│   │   ├── service.sh
│   │   ├── boot-completed.sh
│   │   ├── action.sh
│   │   ├── uninstall.sh
│   │   ├── bin/
│   │   │   └── arm64-v8a/
│   │   │       └── orionctl
│   │   ├── config/
│   │   │   ├── defaults.json
│   │   │   └── source-presets.json
│   │   ├── data/
│   │   │   └── .gitkeep
│   │   ├── logs/
│   │   │   └── .gitkeep
│   │   └── webroot/
│   │       ├── index.html
│   │       ├── assets/
│   │       └── icons/
│   ├── scripts/
│   │   ├── build-module.sh
│   │   ├── install-check.sh
│   │   └── zip-module.sh
│   └── README.md
│
├── bridge/                       # LSPosed module APK source
│   ├── settings.gradle.kts
│   ├── build.gradle.kts
│   ├── gradle.properties
│   ├── app/
│   │   ├── build.gradle.kts
│   │   └── src/
│   │       ├── main/
│   │       │   ├── AndroidManifest.xml
│   │       │   ├── java/dev/orion/expansion/bridge/
│   │       │   │   ├── entry/             # libxposed entry point
│   │       │   │   ├── scope/             # target process filtering
│   │       │   │   ├── hook/              # hook definitions only
│   │       │   │   ├── adapter/           # Orion version adapters
│   │       │   │   ├── ipc/               # bounded IPC client
│   │       │   │   ├── service/           # companion Binder service
│   │       │   │   ├── diagnostics/       # compatibility report
│   │       │   │   └── ui/                # minimal settings / diagnostics
│   │       │   └── assets/
│   │       │       └── xposed/
│   │       ├── test/
│   │       └── androidTest/
│   └── README.md
│
├── native/                        # Shared native CLI / optional daemon
│   ├── Cargo.toml
│   ├── Cargo.lock
│   ├── crates/
│   │   ├── cli/                   # orionctl command parser
│   │   ├── catalog/               # catalog schema + search
│   │   ├── source/                # remote provider clients
│   │   ├── download/              # safe download + resume + hash
│   │   ├── verify/                # APK/module validation
│   │   ├── install/               # installer adapters
│   │   ├── storage/               # JSON/SQLite persistence
│   │   └── protocol/              # IPC request/response models
│   ├── tests/
│   └── README.md
│
├── webui/                         # KernelSU WebUI
│   ├── package.json
│   ├── vite.config.ts
│   ├── tsconfig.json
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── pages/
│   │   │   ├── overview/
│   │   │   ├── discover/
│   │   │   ├── apps/
│   │   │   ├── modules/
│   │   │   ├── sources/
│   │   │   ├── downloads/
│   │   │   └── settings/
│   │   ├── bridge/                # KernelSU JS API wrapper
│   │   ├── state/
│   │   ├── styles/
│   │   └── main.tsx
│   └── README.md
│
├── indexer/                       # Cloud-side public indexer
│   ├── pyproject.toml
│   ├── src/orion_indexer/
│   │   ├── cli.py
│   │   ├── config.py
│   │   ├── providers/
│   │   │   ├── github.py
│   │   │   ├── gitlab.py
│   │   │   ├── codeberg.py
│   │   │   ├── static_json.py
│   │   │   └── base.py
│   │   ├── discovery/
│   │   │   ├── queries.py
│   │   │   ├── scheduler.py
│   │   │   └── cursor.py
│   │   ├── parsers/
│   │   │   ├── android_repo.py
│   │   │   ├── github_release.py
│   │   │   ├── apk_metadata.py
│   │   │   └── module_zip.py
│   │   ├── validation/
│   │   │   ├── dedupe.py
│   │   │   ├── provenance.py
│   │   │   ├── quality.py
│   │   │   └── policy.py
│   │   └── publisher/
│   │       ├── catalog.py
│   │       └── checksums.py
│   ├── queries/
│   │   ├── android-apps.yml
│   │   ├── kernelsu-modules.yml
│   │   └── magisk-modules.yml
│   ├── tests/
│   └── README.md
│
├── adapters/
│   ├── orion-config/
│   │   ├── README.md
│   │   ├── config-template.json
│   │   └── merger/
│   ├── orion-runtime/
│   │   ├── README.md
│   │   ├── compatibility/
│   │   └── fixtures/
│   ├── magisk-alt-repo/
│   ├── kernelsu-module-index/
│   └── apatch-repo/
│
├── schemas/
│   ├── app-record.schema.json
│   ├── module-record.schema.json
│   ├── source.schema.json
│   ├── catalog-manifest.schema.json
│   └── ipc.schema.json
│
├── fixtures/
│   ├── github-search/
│   ├── github-releases/
│   ├── apks/
│   ├── modules/
│   └── orion-builds/
│
└── dist/                          # CI 生成；不提交大体积缓存
    ├── catalog/
    ├── modules/
    ├── manifest.json
    └── manifest.sha256
```

## 1. 目录边界

| 目录 | 能做什么 | 不应该做什么 |
|---|---|---|
| `core/module` | KernelSU ZIP 文件、启动脚本、WebUI 与配置模板 | 存放索引爬虫的 Python 大逻辑 |
| `native` | Root 侧可复用业务逻辑和固定命令接口 | 直接依赖 Compose 或 LSPosed API |
| `bridge` | Hook、目标进程识别、IPC、兼容性报告 | 自己实现下载器、GitHub 全量索引和 Root 安装事务 |
| `indexer` | 云端搜索、解析、校验、索引发布 | 保存用户个人 Token 或设备私有数据 |
| `webui` | 用户交互和 Core API 调用 | 拼接任意 Root Shell 命令 |
| `adapters` | 上游特定接口与兼容层 | 把上游数据结构泄漏到核心业务模型 |
| `schemas` | 版本化 JSON / IPC 契约 | 放运行时状态或密钥 |

## 2. 文件职责

### KernelSU 模块
- `module.prop`：模块 ID、版本、作者和描述。
- `customize.sh`：安装时检查架构、解包和权限处理；不下载执行远程脚本。
- `service.sh`：late_start 阶段的轻量启动；必须可快速退出或启动低负载 worker。
- `boot-completed.sh`：仅用于需要设备完全启动后执行的检查。
- `action.sh`：KernelSU Manager Action 按钮，适合打开诊断日志或触发手动维护任务。
- `uninstall.sh`：清理模块拥有的数据，用户数据删除前需明确策略。
- `webroot/`：KernelSU Manager WebView 页面入口必须为 `index.html`。

### Bridge APK
- `entry/`：Modern Xposed API 102 模块入口。
- `scope/`：只接受 `com.orion.store`，不默认全局 Hook。
- `hook/`：只做少量、可禁用、可版本化的 Hook。
- `adapter/`：按 Orion build fingerprint / 版本实现独立适配。
- `ipc/`：协议版本、超时、错误映射、白名单操作。
- `service/`：运行在 Bridge APK 自己的 UID 中，作为 Root 能力与数据查询的受控边界。
- `diagnostics/`：输出 Hook 命中、方法签名匹配和失败原因，不记录 Token 或个人数据。

## 3. 构建产物

- `orion-expansion-core-<version>-ksu.zip`
- `orion-expansion-bridge-<version>.apk`
- `orion-expansion-catalog-<date>.json.gz`（或分片目录）
- `orion-expansion-checksums.txt`
- `orion-expansion-release-notes.md`

Core ZIP 与 Bridge APK 必须能分别构建、分别升级、分别回滚。
