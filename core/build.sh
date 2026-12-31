#!/bin/sh
# Build orionctl for arm64, build WebUI, and pack the KernelSU module into dist/.
set -eu
cd "$(dirname "$0")/.."
(cd webui && npm run build)
(cd native && cargo ndk -t arm64-v8a build --release)
version=$(sed -n 's/^version=//p' core/module/module.prop)
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp core/module/module.prop core/module/*.sh "$stage/"
cp -r core/module/webroot "$stage/webroot"
mkdir -p "$stage/bin" dist
cp native/target/aarch64-linux-android/release/orionctl "$stage/bin/"
python3 - "$stage" "dist/orion-expansion-core-$version-ksu.zip" <<'PY'
import sys, zipfile
from pathlib import Path
stage, out = Path(sys.argv[1]), sys.argv[2]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
    for path in sorted(p for p in stage.rglob("*") if p.is_file()):
        archive.write(path, path.relative_to(stage).as_posix())
print(out)
PY
