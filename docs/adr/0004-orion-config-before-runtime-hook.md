# ADR-0004：先做 Developer Config 聚合，再做深度 Runtime Hook

- 状态：Accepted
- 日期：2026-12-31

## 决策

首先实现 Orion Developer Config 聚合器，验证数据格式、去重和来源归因；只有稳定聚合路径通过后，才针对确定版本实现 LSPosed 深度 Hook。

## 原因

- Developer Config 已是上游提供的集成入口。
- Hook Orion 私有方法存在类名、签名、Kotlin suspend 和版本变化风险。
- 可以先验证索引与模型映射，不把所有开发风险集中到 Hook。

## 代价

- 用户需要手动启用 Developer Config。
- 聚合器需要遵守 Orion-Data 许可与归因要求。
