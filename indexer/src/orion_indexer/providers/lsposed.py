"""Turn the LSPosed module repository list into Orion app items. No APK parsing is needed.

githubRepo stays empty on purpose: release tags there are "versionCode-versionName",
so Orion must not compare or replace the download with them.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from ..publisher import categories

URLS = ("https://modules.lsposed.org/modules.json",
        "https://backup.modules.lsposed.org/modules.json")
SOURCE = "LSPosed module repository (https://modules.lsposed.org/)"
DEBUG_PREFIX = "[Debug build: updates may require reinstalling]"
PRERELEASE_PREFIX = "[Pre-release]"
_HOST = "https://github.com/"
# The list rarely sets isPrerelease, so the release name is checked too.
_UNSTABLE = re.compile(r"(?<![a-z])(alpha|beta|canary|nightly|rc)(?![a-z])", re.I)


def _apks(release: dict) -> list[dict]:
    return [a for a in release.get("releaseAssets") or []
            if str(a.get("name", "")).lower().endswith(".apk")
            and str(a.get("downloadUrl", "")).startswith(_HOST) and a.get("size", 0) > 0]


def _is_debug(asset: dict) -> bool:
    return "debug" in asset["name"].lower()


def pick(releases: list[dict], cutoff: str) -> tuple[dict, list[dict]] | None:
    """Stable release build, then pre-release, then debug; newest first within each."""
    usable = sorted((r for r in releases if not r.get("isDraft") and (r.get("publishedAt") or "") >= cutoff),
                    key=lambda r: r["publishedAt"], reverse=True)
    for debug, prerelease in ((False, False), (False, True), (True, False), (True, True)):
        for release in usable:
            assets = [a for a in _apks(release) if _is_debug(a) == debug]
            if bool(release.get("isPrerelease")) == prerelease and assets:
                return release, assets
    return None


def to_items(modules: list[dict], *, max_age_days: int = 365, now: datetime | None = None) -> list[dict]:
    """One item per visible module with an APK released within a year. Stars only sort."""
    cutoff = ((now or datetime.now(timezone.utc)) - timedelta(days=max_age_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    items = []
    for module in sorted(modules, key=lambda m: (-(m.get("stargazerCount") or 0), m.get("name", ""))):
        package = module.get("name", "")
        if module.get("hide") or not re.fullmatch(r"[A-Za-z][\w.]+", package):
            continue
        picked = pick(module.get("releases") or [], cutoff)
        if picked is None:
            continue
        release, assets = picked
        # arm64 and universal builds first.
        assets.sort(key=lambda a: (any(x in a["name"].lower() for x in ("armeabi", "x86")), a["name"]))
        variants = [{
            "arch": "ARMv8a" if "arm64" in a["name"].lower() else "Universal",
            "url": a["downloadUrl"],
            "size": a["size"],
            "name": a["name"],
            "date": release["publishedAt"],
            "id": release["databaseId"] * 100 + index,
        } for index, a in enumerate(assets)]
        name = module.get("description") or package
        summary = module.get("summary") or ""
        description = summary
        if release.get("isPrerelease") or _UNSTABLE.search(f"{release.get('name')} {release.get('tagName')}"):
            description = f"{PRERELEASE_PREFIX} {description}".strip()
        if _is_debug(assets[0]):
            description = f"{DEBUG_PREFIX} {description}".strip()
        version = re.sub(r"^\d+-", "", release.get("tagName") or release.get("name") or "")
        authors = module.get("collaborators") or []
        links = [module.get("sourceUrl"), module.get("homepageUrl")]
        # The author's repository; "url" is only the Xposed-Modules-Repo release mirror.
        upstream = next((u for u in links if isinstance(u, str) and u.startswith(_HOST)
                         and "/" in u[len(_HOST):].strip("/")), "")
        items.append({
            "id": f"oe-lsp-{package}",
            "name": name,
            "description": description,
            "icon": "",
            "author": authors[0].get("name") or authors[0].get("login") if authors else "LSPosed",
            "category": categories.from_github(name, summary, ["lsposed", "xposed-module"]),
            "platform": "Android",
            "githubRepo": "",
            "repoUrl": upstream or module.get("url") or f"{_HOST}Xposed-Modules-Repo/{package}",
            "packageName": package,
            "version": version,
            "latestVersion": version,
            "downloadUrl": variants[0]["url"],
            "size": f"{variants[0]['size'] / 1024 ** 2:.1f} MB",
            "variants": variants,
            # Used for deduplication only and removed before publishing.
            "sourceCode": upstream,
        })
    return items
