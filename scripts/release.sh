#!/bin/sh
# Test, build the signed Bridge APK and the Core ZIP, and write checksums to dist/release/.
set -eu
cd "$(dirname "$0")/.."
(cd indexer && PYTHONPATH=src "$([ -x .venv/bin/python ] && echo .venv/bin/python || echo python3)" -m unittest discover -s tests)
(cd native && cargo test)
core=$(sed -n 's/^version=//p' core/module/module.prop)
core/build.sh
(cd bridge && ./gradlew testDebugUnitTest assembleRelease)
apk=bridge/app/build/outputs/apk/release/app-release.apk
[ -f "$apk" ] || { echo "signed APK missing: check RELEASE_* gradle properties" >&2; exit 1; }
rm -rf dist/release
mkdir -p dist/release
cp "dist/orion-expansion-core-$core-ksu.zip" dist/release/
cp "$apk" "dist/release/orion-expansion-bridge-$core.apk"
(cd dist/release && sha256sum -- *.zip *.apk > SHA256SUMS)
ls -l dist/release
