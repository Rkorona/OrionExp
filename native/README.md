# Native Core

`orionctl`（Rust）。目前只有 `diagnostics`（只读，输出 JSON）和 `version`。

```sh
cargo test              # 在 native/ 下运行
../core/build.sh        # 交叉编译并打包 KernelSU 模块到 ../dist/
```

打包需要 `cargo-ndk`、Android NDK 和 `aarch64-linux-android` target。刷入后在 KernelSU Manager 中点模块的 Action 按钮查看报告。
