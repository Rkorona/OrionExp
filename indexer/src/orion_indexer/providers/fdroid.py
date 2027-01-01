"""Turn an F-Droid index-v2.json into Orion app items. No APK parsing is needed.

githubRepo stays empty on purpose: the APK may be signed by the F-Droid repository, so
Orion must not swap the download for an upstream GitHub release.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..publisher import categories

# name -> (index URL, repository base URL, package page prefix)
REPOS = {
    "izzy": ("https://apt.izzysoft.de/fdroid/repo/index-v2.json",
             "https://apt.izzysoft.de/fdroid/repo",
             "https://apt.izzysoft.de/fdroid/index/apk/"),
    "fdroid": ("https://f-droid.org/repo/index-v2.json",
               "https://f-droid.org/repo",
               "https://f-droid.org/packages/"),
}
_ARCH = {"arm64-v8a": "ARMv8a", "armeabi-v7a": "ARMv7a"}


def _text(value: object) -> object:
    """Pick the English entry of a localized field, else the first one."""
    if not isinstance(value, dict) or not value:
        return None
    return value.get("en-US") or value.get("en") or value[sorted(value)[0]]


def _abis(version: dict) -> list[str]:
    return version["manifest"].get("nativecode") or []


def to_items(index: dict, repo: str, *, max_age_days: int = 365,
             now: datetime | None = None) -> list[dict]:
    """Newest arm64-compatible release of every recently updated package."""
    _, base, page = REPOS[repo]
    cutoff = ((now or datetime.now(timezone.utc)) - timedelta(days=max_age_days)).timestamp() * 1000
    items = []
    for package, data in sorted(index["packages"].items()):
        usable = [v for v in data["versions"].values()
                  # Entries with a release channel are betas.
                  if not v.get("releaseChannels")
                  and (not _abis(v) or "arm64-v8a" in _abis(v) or "armeabi-v7a" in _abis(v))]
        arm64 = [v for v in usable if not _abis(v) or "arm64-v8a" in _abis(v)]
        if not arm64:
            continue
        newest = max(arm64, key=lambda v: v["manifest"]["versionCode"])
        if newest["added"] < cutoff:
            continue
        name = newest["manifest"]["versionName"]
        variants = []
        for v in sorted((v for v in usable if v["manifest"]["versionName"] == name),
                        key=lambda v: (v not in arm64, -v["manifest"]["versionCode"])):
            abis = _abis(v)
            variants.append({
                "arch": _ARCH.get(abis[0], "Universal") if len(abis) == 1 else "Universal",
                "url": base + v["file"]["name"],
                "size": v["file"]["size"],
                "name": v["file"]["name"].lstrip("/"),
                "date": datetime.fromtimestamp(v["added"] / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "id": v["manifest"]["versionCode"],
            })
        meta = data["metadata"]
        description = _text(meta.get("summary")) or ""
        if newest.get("antiFeatures"):
            description = f"[Anti-features: {', '.join(sorted(newest['antiFeatures']))}] {description}".strip()
        icon = _text(meta.get("icon"))
        item = {
            "id": f"oe-fd-{package}",
            "name": _text(meta.get("name")) or package,
            "description": description,
            "icon": base + icon["name"] if icon else "",
            "author": meta.get("authorName") or repo,
            "category": categories.from_fdroid(
                meta.get("categories") or [], f"{_text(meta.get('name'))} {_text(meta.get('summary'))}"),
            "platform": "Android",
            "githubRepo": "",
            "repoUrl": page + package,
            "packageName": package,
            "version": name,
            "latestVersion": name,
            "downloadUrl": variants[0]["url"],
            "size": f"{variants[0]['size'] / 1024 ** 2:.1f} MB",
            "variants": variants,
            "sourceCode": meta.get("sourceCode", ""),
        }
        shots = _text((meta.get("screenshots") or {}).get("phone"))
        if shots:
            item["screenshots"] = [base + s["name"] for s in shots]
        if meta.get("license"):
            item["license"] = meta["license"]
        items.append(item)
    return items
