# KernelSU WebUI

TypeScript + React + Vite。提供目录同步、搜索、下载、模块管理、诊断和日志，通过 KernelSU JS API 调用受限的 `orionctl` 命令，不得拼接任意 Root Shell 命令。

```sh
npm ci
npm run build
```

`core/build.sh` 会自动构建并打入模块的 `webroot/`。
