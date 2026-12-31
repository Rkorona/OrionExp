# ADR-0001：不修改或重新打包 Orion Store APK

- 状态：Accepted
- 日期：2026-12-31

## 决策

不 Fork Orion Store，不修改其 APK，不重新签名，不把扩展代码嵌入 Orion APK。深度集成通过 LSPosed Modern Xposed API；稳定集成通过 Orion Developer Config 聚合器。

## 原因

- 保持上游官方 APK 签名和升级渠道。
- 降低每次上游发布都要重新合并源码的维护成本。
- 扩展可独立启停、升级和回滚。

## 代价

- Hook 依赖运行时框架且受上游内部实现变化影响。
- 需要管理 Bridge APK 和 Core ZIP 两个安装产物。
- 不支持 LSPosed 的用户只能使用 Core WebUI 和配置聚合路径。
