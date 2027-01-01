"""Turn the LSPosed module repository list into Orion app items. No APK parsing is needed.

githubRepo stays empty on purpose: release tags there are "versionCode-versionName",
so Orion must not compare or replace the download with them.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from ..publisher import categories

log = logging.getLogger(__name__)

URLS = ("https://modules.lsposed.org/modules.json",
        "https://backup.modules.lsposed.org/modules.json")
SOURCE = "LSPosed module repository (https://modules.lsposed.org/)"
DEBUG_PREFIX = "[Debug build: updates may require reinstalling]"
PRERELEASE_PREFIX = "[Pre-release]"
_HOST = "https://github.com/"
# The list rarely sets isPrerelease, so the release name is checked too.
_UNSTABLE = re.compile(r"(?<![a-z])(alpha|beta|canary|nightly|rc)(?![a-z])", re.I)


def _apks(release: dict) -> list[dict]:
    result = []
    for a in release.get("releaseAssets") or []:
        if not isinstance(a, dict):
            continue
        size = a.get("size")
        if (
            isinstance(size, (int, float))
            and not isinstance(size, bool)
            and size > 0
            and str(a.get("name", "")).lower().endswith(".apk")
            and str(a.get("downloadUrl", "")).startswith(_HOST)
        ):
            result.append(a)
    return result


def _is_debug(asset: dict) -> bool:
    return "debug" in asset["name"].lower()


def _is_prerelease(release: dict) -> bool:
    return bool(release.get("isPrerelease")) or bool(
        _UNSTABLE.search(f"{release.get('name') or ''} {release.get('tagName') or ''}")
    )


def pick(releases: list[dict], cutoff: str) -> tuple[dict, list[dict]] | None:
    """Stable release build, then pre-release, then debug; newest first within each."""
    usable = sorted((r for r in releases if isinstance(r, dict) and not r.get("isDraft") and (r.get("publishedAt") or "") >= cutoff),
                    key=lambda r: r["publishedAt"], reverse=True)
    for debug, prerelease in ((False, False), (False, True), (True, False), (True, True)):
        for release in usable:
            assets = [a for a in _apks(release) if _is_debug(a) == debug]
            if _is_prerelease(release) == prerelease and assets:
                return release, assets
    return None


def to_items(modules: list[dict], *, max_age_days: int = 365, now: datetime | None = None) -> list[dict]:
    """One item per visible module with an APK released within a year. Stars only sort."""
    cutoff = ((now or datetime.now(timezone.utc)) - timedelta(days=max_age_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    items = []
    for module in sorted((m for m in modules if isinstance(m, dict)), key=lambda m: (-(m.get("stargazerCount") or 0), m.get("name", ""))):
        package = module.get("name", "")
        if module.get("hide") or not isinstance(package, str) or not re.fullmatch(r"[A-Za-z][\w.]+", package):
            continue
        try:
            picked = pick(module.get("releases") or [], cutoff)
            if picked is None:
                continue
            release, assets = picked
            db_id = release.get("databaseId")
            if not isinstance(db_id, int) or isinstance(db_id, bool):
                continue
            # arm64 and universal builds first.
            assets.sort(key=lambda a: (any(x in a["name"].lower() for x in ("armeabi", "x86")), a["name"]))
            stride = max(100, len(assets))
            variants = [{
                "arch": "ARMv8a" if "arm64" in a["name"].lower() else "Universal",
                "url": a["downloadUrl"],
                "size": a["size"],
                "name": a["name"],
                "date": release["publishedAt"],
                "id": db_id * stride + index,
            } for index, a in enumerate(assets)]
            name = module.get("description") or package
            summary = module.get("summary") or ""
            description = summary
            if _is_prerelease(release):
                description = f"{PRERELEASE_PREFIX} {description}".strip()
            if _is_debug(assets[0]):
                description = f"{DEBUG_PREFIX} {description}".strip()
            version = re.sub(r"^\d+-", "", release.get("tagName") or release.get("name") or "")
            authors = module.get("collaborators") or []
            first_author = authors[0] if authors and isinstance(authors[0], dict) else {}
            author_name = first_author.get("name") or first_author.get("login") or "LSPosed"
            links = [module.get("sourceUrl"), module.get("homepageUrl")]
            # The author's repository; "url" is only the Xposed-Modules-Repo release mirror.
            upstream = next((u for u in links if isinstance(u, str) and u.startswith(_HOST)
                             and "/" in u[len(_HOST):].strip("/")), "")
            items.append({
                "id": f"oe-lsp-{package}",
                "name": name,
                "description": description,
                "icon": "",
                "author": author_name,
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
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            log.warning("lsposed: skipping malformed module %s: %s", package, exc)
            continue
    return items
