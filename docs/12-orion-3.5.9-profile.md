# 12 — Orion 3.5.9 兼容性档案（静态分析）

以下类名经过 R8 混淆，只对这一个构建有效。结论来自 jadx 1.5.7 反编译，首选注入点已在实机验证生效。反编译产物不入库。

## 指纹

- 包名 / 版本：`com.orion.store`，3.5.9（60）
- APK SHA-256：`975f2f8b134f65240a2b1b4cfacd1d69cd4c575fbb2c127ffbe692bc8c6771be`
- classes.dex：`5b9be4a03c0a55c183101b683a3033cf38e27e53ee84612e75607befee89e258`
- classes2.dex：`4e33b1605739847133ac7132e28b87d6a16aef14bb39264a1d4662c41461d140`
- 签名证书 SHA-256：`8b33662c973523c997703acbe403aaa35bb38e578b70b138eac5d8b3f325c0d5`

## 相关类

| 类 | 作用 |
|---|---|
| `o01` | 静态地址列表：`a` = config.json，`b` = apps.json，`c` = mirror.json（各 4 个镜像） |
| `ev4` | 目录仓库；`c(ga5, boolean, boolean, …)` 加载目录（suspend） |
| `ga5` | 设置对象；`w1` = devConfigEnabled，`x1` = devConfigUrl |
| `qr5` | 设置存于 `filesDir/settings.json` |
| `pv3` / `wz3` | 网络封装 / HTTP 客户端 |

## 候选注入点（首选）

把 `o01.b` 的第 0 项换成扩展目录的 apps.json 地址。列表由 `Arrays.asList` 构造，可原地 `set`，不需要 Hook 混淆方法。修改前核对版本号和原地址内容，任一不符即不动。

## 验证情况

- 修改时机（`Application.onCreate` 之前）有效，应用页显示扩展目录数量（2237）。
- 分类、详情、更新检查、下载回归均正常。
- 回退实测通过（临时指向无效域名后，Orion 回退显示官方目录 2137，未崩溃）。
- 版本不符跳过逻辑已由单元测试 `CatalogRedirectTest` 覆盖；待 Orion 新版本发布后做实机复验。

> Bridge 1.1.0 起不再使用固定类名 `o01` 和版本号，改用 DexKit 按官方地址查找。
