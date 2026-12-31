#!/bin/sh
# 一键发布。用法：scripts/publish.sh 1.0.1 [--dry-run]
# 发布前先在 CHANGELOG.md 写好 "## 1.0.1" 段落。中途失败可用同一命令重跑。
set -eu
cd "$(dirname "$0")/.."
die() { echo "错误：$*" >&2; exit 1; }

v=${1:-}; dry=${2:-}
echo "$v" | grep -Eq '^[0-9]+\.[0-9]+\.[0-9]+$' || die "用法：$0 X.Y.Z [--dry-run]"
[ -z "$dry" ] || [ "$dry" = --dry-run ] || die "未知参数：$dry"
tag="v$v"
prop=core/module/module.prop
gradle=bridge/app/build.gradle.kts

[ "$(git branch --show-current)" = main ] || die "请在 main 分支运行"
[ -z "$(git status --porcelain | grep -v ' CHANGELOG.md$' || true)" ] || die "除 CHANGELOG.md 外还有未提交改动"
git fetch -q origin
git merge-base --is-ancestor origin/main HEAD || die "本地落后于 origin/main，请先 git pull --rebase"
gh auth status >/dev/null 2>&1 || die "gh 未登录"
if gh release view "$tag" >/dev/null 2>&1; then
    grep -q "\"version\": \"$tag\"" update.json && die "$tag 已发布"
    released=1
else
    released=
fi
notes=$(mktemp)
awk -v v="$v" '/^## /{on = ($2 == v || index($2, v "（") == 1); next} on' CHANGELOG.md > "$notes"
grep -q '[^[:space:]]' "$notes" || die "CHANGELOG.md 里没有 \"## $v\" 段落"

committed=
cleanup() {
    [ -n "$committed" ] || git checkout -q -- "$prop" "$gradle"
    rm -f "$notes"
}
trap cleanup EXIT

if [ -z "$released" ]; then
    if [ "$(sed -n 's/^version=//p' $prop)" != "$tag" ]; then
        code=$(($(sed -n 's/^versionCode=//p' $prop) + 1))
        bcode=$(($(sed -n 's/^ *versionCode = //p' $gradle) + 1))
        sed -i "s/^version=.*/version=$tag/; s/^versionCode=.*/versionCode=$code/" $prop
        sed -i "s/versionCode = .*/versionCode = $bcode/; s/versionName = .*/versionName = \"$v\"/" $gradle
    fi

    scripts/release.sh

    if [ -n "$dry" ]; then
        echo "演练完成：未提交、未推送、未发布。说明如下："; cat "$notes"; exit 0
    fi
    printf '确认公开发布 %s？[y/N] ' "$tag"
    read -r answer
    [ "$answer" = y ] || die "已取消"

    git add CHANGELOG.md "$prop" "$gradle"
    git diff --cached --quiet || git commit -qm "chore(release): $v"
    committed=1
    git push -q origin main

    sha=$(git rev-parse HEAD)
    echo "等待 CI..."
    run=
    for _ in $(seq 30); do
        run=$(gh run list -w CI -c "$sha" --json databaseId -q '.[0].databaseId')
        [ -n "$run" ] && break
        sleep 5
    done
    [ -n "$run" ] || die "找不到 CI 运行记录"
    gh run watch "$run" --exit-status >/dev/null || die "CI 失败：gh run view $run --log-failed"

    gh release create "$tag" dist/release/* --target "$sha" \
        --title "Orion Expansion $v" --notes-file "$notes"
else
    [ -z "$dry" ] || die "$tag 的 Release 已存在，仅剩 update.json 待更新"
    committed=1
fi

# update.json 最后更新，避免下载链接在 Release 创建前生效。
code=$(sed -n 's/^versionCode=//p' $prop)
sed -i "s/\"version\": .*/\"version\": \"$tag\",/; s/\"versionCode\": .*/\"versionCode\": $code,/; s#download/v[0-9.]*/orion-expansion-core-v[0-9.]*-ksu#download/$tag/orion-expansion-core-$tag-ksu#" update.json
git add update.json
git diff --cached --quiet || git commit -qm "chore(release): point update.json to $v"
git push -q origin main
gh workflow run publish.yml || echo "警告：目录发布未触发，可稍后手动运行" >&2
echo "完成：$(gh release view "$tag" --json url -q .url)"
