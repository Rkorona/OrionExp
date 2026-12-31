# Upstream adapters

这里放置 Orion Developer Config 聚合器、Orion Runtime 版本适配、Magisk Alt Repo、KernelSU 模块索引和 APatch 仓库适配器。

每个适配器负责把上游格式转换为 `schemas/` 定义的内部数据契约，不让上游专有模型泄漏到核心业务层。
