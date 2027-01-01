# Orion Expansion

Orion Store 的第三方非官方扩展：扩展应用目录、KernelSU 模块与可选的 LSPosed Bridge。与 Orion Store、KernelSU、LSPosed 的作者无隶属或背书关系。

## 组件

- **Core**（KernelSU 模块，仅 arm64）：WebUI 中同步目录、搜索、下载、浏览线上模块目录并在检查后安装、管理模块和查看日志。
- **Bridge**（LSPosed 模块，可选）：让 Orion 读取扩展目录；无法识别目录地址时不改动。
- **可选源**：Bridge 中可分别开启 IzzyOnDroid 和 F-Droid（默认关闭），只提供近一年更新过的应用的最新版本。另有 LSPosed 官方模块仓库源（默认关闭），不限星数，可能包含预发布版或 debug 版（有标注）。
- **Catalog**：每日由 GitHub Actions 生成。扩展条目为自动发现，未经 Orion 审核。

## 安装

1. 从 Releases 下载 ZIP、APK 和 `SHA256SUMS`，运行 `sha256sum -c SHA256SUMS` 校验。
2. 在 KernelSU 管理器中刷入 Core ZIP，重启。
3. （可选）安装 Bridge APK，在 LSPosed 中启用，作用域只选 Orion Store，然后强制停止并重开 Orion。

如果之前装过 debug 版 Bridge，签名不同，需要先卸载。

## 回滚

- **Bridge**：打开应用内停用开关，或在 LSPosed 中停用模块，再重开 Orion。
- **Core**：在 KernelSU 管理器中停用或卸载后重启。卸载会删除 `/data/adb/orion_expansion`。
- **降级**：卸载当前版本，刷入或安装旧版 Release。

## 测试环境

| 项目 | 版本 |
|---|---|
| 设备 | Samsung SM-S9380，Android 17（API 37） |
| KernelSU | samsung-v2.2 |
| LSPosed | 2.2.3（7982），API 102 |
| Orion Store | 3.5.9（60） |

其他环境未验证。

## 构建与发布

发新版：

1. 在 `CHANGELOG.md` 顶部写 `## X.Y.Z` 段落。
2. 运行 `scripts/publish.sh X.Y.Z --dry-run` 演练（只测试和构建）。
3. 去掉 `--dry-run` 正式发布，按提示输入 `y`。

只想本地构建时用 `scripts/release.sh`，它运行测试并在 `dist/release/` 生成产物。签名读取 `~/.gradle/gradle.properties` 中的 `RELEASE_STORE_FILE`、`RELEASE_STORE_PASSWORD`、`RELEASE_KEY_ALIAS`、`RELEASE_KEY_PASSWORD`。

设计文档见 [docs/00-design-overview.md](docs/00-design-overview.md)。

## 许可与归属

本项目使用 [GPL-3.0](LICENSE)。目录数据修改自 [Orion-Data](https://github.com/RookieEnough/Orion-Data)（Copyright (C) 2025-2026 RookieEnough），详见 [NOTICE](NOTICE)。所链接的应用保留各自的许可。
