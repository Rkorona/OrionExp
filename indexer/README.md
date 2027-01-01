# Cloud Indexer

GitHub Repository Search → Releases → 候选目录 JSON。扫描只支持 GitHub 来源和 Android 应用（F-Droid 兼容源在聚合阶段接入），索引不宣称完整收录。

## 使用

```sh
cd indexer
python3 -m venv .venv
.venv/bin/pip install -e .
GITHUB_TOKEN=$(gh auth token) .venv/bin/orion-indexer --max-repos 30
.venv/bin/python -m unittest discover -s tests -v
```

输出默认写到 `../dist/catalog/candidates.json`。查询定义在 `queries/`；带 `new_projects: true` 的是 3–19 星新项目通道，每次最多扫描 100 个（不占 `--max-repos`），要求有许可证、描述且一年内发过版。`repos.txt` 是手动收录清单（每行 `owner/repo`），不受 topic、`--max-repos` 和星数门槛限制。

## 行为

- 增量合并：只有成功扫描的结果才会更新或删除条目；请求失败时保留旧记录。
- 优先扫描从未检查或最久未检查的仓库；扫描时间（含没有 APK 的仓库）记录在输出目录的 `scan-state.json`。
- 有正式包时排除 debug 包（只有 debug 包时保留并标注）；排除 Alpine/Linux 的 `.apk`；同一 Release 有手机版时排除 TV/手表版（仅按文件名中的独立词判断）。
- ETag 缓存；限流等待超过 `--max-wait` 时停止本轮。
- 输出为原子写入，带内容 SHA-256（`sources`/`apps`/`modules` 的规范化 JSON）。
- 旧目录损坏时拒绝运行，不会覆盖。

退出码：`0` 成功，`2` 配置或旧目录错误，`3` 部分成功（已写入），`4` 失败（未写入）。

## 尚未实现

APK 签名解析、`.apks/.xapk` 元数据、GitLab/Codeberg、线上模块目录发布（模块 ZIP 解析器和仓库适配器已有，尚未接入定时流水线）。记录级别因此最高为 `parsed`。长期未被搜索命中的旧条目暂不会过期。

## Orion 聚合

```sh
.venv/bin/orion-aggregate --base-url https://<托管目录>
```

读取候选目录和官方 `apps.json` / `config.json`，输出到 `../dist/orion/`。同时生成署名用的 `README.md`、`NOTICE.md` 和 `LICENSE`，托管时需一并发布。官方条目原样保留，扩展条目跳过已收录仓库，默认要求 3 星以上（`--min-stars`）。扩展条目的 `packageName` 和版本号用 HTTP Range 从 APK 清单读取（`--max-apk`），按包名与官方去重；解析失败的条目没有包名。

发布前检查官方数据的关键字段（覆盖率和类型），不符合时退出码 `2`、不写任何文件，线上保留上一版。被去重跳过的条目记录在 `dedupe-report.json`（仓库、包名、原因、匹配到的条目 id）。

### F-Droid 兼容源

`orion-aggregate --fdroid izzy --fdroid fdroid` 读取 `index-v2.json`，按组合额外生成 `apps-izzy.json`、`apps-fdroid.json`、`apps-izzy-fdroid.json` 及各自的 `-nodebug` 版本，`apps.json` 不含这些源。只收近一年更新过的应用的最新版本，按包名和源码仓库去重。任一索引读取失败时整次聚合不写文件。远程索引先验证 `entry.jar` 的签名和固定证书指纹，再核对索引的 SHA-256，因此需要 JDK（`jarsigner`、`keytool`）；本地文件参数不做校验。

### 模块目录

`python -m orion_indexer.discovery.modules` 生成 `modules.json`，来源依次为：

1. KernelSU 官方模块仓库（`modules.kernelsu.org/api/v1/`），取最新稳定版，ZIP 的大小、SHA-256 和模块 ID 必须与仓库记录一致。脚本类条目不收。仓库登记过的 ID 不允许被其他来源占用。
2. `module-repos.txt` 手动清单。
3. GitHub topic 搜索：`kernelsu-module` 3 星起、`magisk-module` 10 星起（10 / 50 星以下按更新时间单独搜索）。低于 50 / 200 星的仓库还须有许可证、描述、`versionCode`，且一年内发过版。

ZIP 上限 64 MB，只读解析，不执行任何脚本。排除两年未发版和无法解析的项目。

## 自动发布

`.github/workflows/publish.yml` 每天运行一次，也可在 Actions 页面手动触发（`Run workflow`）。扫描状态保存在 `gh-pages` 分支的 `catalog/` 目录。该分支每次发布都压成单个提交，不保留历史。
