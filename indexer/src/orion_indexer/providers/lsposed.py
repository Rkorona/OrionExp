"""Turn the LSPosed module repository list into Orion app items. No APK parsing is needed.

githubRepo stays empty on purpose: release tags there are "versionCode-versionName",
so Orion must not compare or replace the download with them.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from ..discovery import media as repo_media
from ..publisher import categories, catalog

log = logging.getLogger(__name__)

URLS = ("https://modules.lsposed.org/modules.json",
        "https://backup.modules.lsposed.org/modules.json")
SOURCE = "LSPosed module repository (https://modules.lsposed.org/)"
DEBUG_PREFIX = "[Debug build: updates may require reinstalling]"
PRERELEASE_PREFIX = "[Pre-release]"
_HOST = "https://github.com/"
# The list rarely sets isPrerelease, so the release name is checked too.
_UNSTABLE = re.compile(r"(?<![a-z])(alpha|beta|canary|nightly|rc)(?![a-z])", re.I)

_IGNORED_OWNERS = {
    "xposed-modules-repo",
    "lsposed",
    "topjohnwu",
    "rovo89",
    "rookieenough",
    "sponsors",
    "topics",
    "orgs",
    "marketplace",
    "features",
    "apps",
    "settings",
    "notifications",
    "explore",
    "search",
    "about",
    "pricing",
    "login",
    "join",
}
_GITHUB_LINK_RE = re.compile(
    r"\[(?P<label>[^\]]*)\]\((?P<md_url>https://github\.com/[^)\s]+)\)"
    r"|(?P<bare_url>https://github\.com/[A-Za-z0-9-]+/[A-Za-z0-9._-]+(?:/[^\s)>\]\"']*)?)"
)
_SOURCE_KW_RE = re.compile(
    r"源码|源代码|源仓库|仓库|开源|问题反馈|反馈|项目地址|source(?:\s*code)?|repositor(?:y|ies)|\brepo\b|upstream|origin|feedback|issues?",
    re.I,
)
_DEP_KW_RE = re.compile(
    r"依赖|感谢|致谢|参考|基于|灵感|credits?|thanks?|based\s+on|inspired|librar(?:y|ies)|dependenc(?:y|ies)|framework|sdk",
    re.I,
)
_NON_SOURCE_SUBPATHS = {"sponsors", "stargazers", "forks", "watchers", "network"}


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


def _github_slug(url: str) -> str | None:
    if not isinstance(url, str) or not url.startswith(_HOST):
        return None
    parts = url[len(_HOST):].split("?", 1)[0].split("#", 1)[0].strip("/").split("/")
    if len(parts) < 2:
        return None
    owner, repo = parts[0], parts[1].removesuffix(".git")
    if not owner or not repo or not re.fullmatch(r"[A-Za-z0-9-]+", owner) or not re.fullmatch(r"[A-Za-z0-9._-]+", repo):
        return None
    if owner.lower() in _IGNORED_OWNERS:
        return None
    if len(parts) >= 3 and parts[2].lower() in _NON_SOURCE_SUBPATHS:
        return None
    return f"{owner}/{repo}"


def extract_upstream_repo(readme: str, package: str = "") -> str:
    """Best-effort extraction of an upstream GitHub repository URL from a mirror README."""
    if not readme:
        return ""
    scores: dict[str, int] = {}
    canonical: dict[str, str] = {}
    pkg_tokens = {t for t in re.split(r"[._-]+", package.lower()) if len(t) >= 4}

    for match in _GITHUB_LINK_RE.finditer(readme):
        url = (match.group("md_url") or match.group("bare_url") or "").rstrip(".,;:!?")
        slug = _github_slug(url)
        if not slug:
            continue
        key = slug.lower()
        canonical.setdefault(key, f"{_HOST}{slug}")
        label = match.group("label") or ""
        start, end = match.span()
        ctx_before = readme[max(0, start - 32):start]
        ctx_after = readme[end:min(len(readme), end + 24)]

        delta = 1
        if _SOURCE_KW_RE.search(label):
            delta += 6
        elif _SOURCE_KW_RE.search(ctx_before) or _SOURCE_KW_RE.search(ctx_after):
            delta += 4
        if _DEP_KW_RE.search(label) or _DEP_KW_RE.search(ctx_before):
            delta -= 4
        # Plain root repo links are slightly stronger than deep links into subpaths.
        path_parts = url[len(_HOST):].split("?", 1)[0].split("#", 1)[0].strip("/").split("/")
        if len(path_parts) == 2:
            delta += 1
        repo_name = slug.split("/", 1)[1].lower()
        if any(tok in repo_name or repo_name in tok for tok in pkg_tokens):
            delta += 2
        scores[key] = scores.get(key, 0) + delta

    if not scores:
        return ""
    best_key, best_score = max(scores.items(), key=lambda kv: (kv[1], kv[0]))
    if best_score >= 3:
        return canonical[best_key]
    # Single unambiguous candidate in a README with no negative score.
    if len(scores) == 1 and best_score >= 1:
        return canonical[best_key]
    return ""


def _load_cache(path: Path | None) -> dict[str, dict]:
    if path is None or not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_cache(path: Path | None, cache: dict[str, dict]) -> None:
    if path is None:
        return
    try:
        catalog.write_json(cache, path)
    except OSError as exc:
        log.warning("lsposed: cannot write cache %s: %s", path, exc)


def _enrich_one(
    item: dict,
    *,
    fetch_text: Callable[[str], str | None],
    media_fetcher: Callable[[str], dict[str, object]],
    stamp: str,
) -> tuple[str, dict]:
    package = item["packageName"]
    upstream = item.get("sourceCode") or ""
    if not upstream:
        mirror_readme = fetch_text(f"https://raw.githubusercontent.com/Xposed-Modules-Repo/{package}/HEAD/README.md")
        if mirror_readme is None:
            mirror_readme = fetch_text(f"https://raw.githubusercontent.com/Xposed-Modules-Repo/{package}/HEAD/readme.md")
        if mirror_readme:
            upstream = extract_upstream_repo(mirror_readme, package)
    icon = item.get("icon") or ""
    screenshots = list(item.get("screenshots") or [])
    slug = _github_slug(upstream) if upstream else None
    if not icon and slug:
        try:
            media = media_fetcher(slug)
            icon = str(media.get("icon") or "")
            if not screenshots and isinstance(media.get("screenshots"), list):
                screenshots = list(media["screenshots"])
        except OSError as exc:
            log.warning("lsposed: media fetch failed for %s (%s): %s", package, slug, exc)
    if not icon:
        try:
            mirror_media = media_fetcher(f"Xposed-Modules-Repo/{package}")
            icon = str(mirror_media.get("icon") or "")
            if not screenshots and isinstance(mirror_media.get("screenshots"), list):
                screenshots = list(mirror_media["screenshots"])
        except OSError as exc:
            log.warning("lsposed: mirror media fetch failed for %s: %s", package, exc)
    return package, {
        "upstream": upstream,
        "icon": icon,
        "screenshots": screenshots,
        "checkedAt": stamp,
    }


def enrich_items(
    items: list[dict],
    *,
    cache_path: Path | None = None,
    max_fetch: int = 1500,
    max_age_days: int = 30,
    max_workers: int = 8,
    fetch_text: Callable[[str], str | None] = repo_media._default_fetch_text,
    media_fetcher: Callable[[str], dict[str, object]] = repo_media.fetch_repo_media,
    now: datetime | None = None,
) -> tuple[int, int]:
    """Resolve upstream GitHub repos from mirror READMEs and fetch missing icons/screenshots.

    Keeps githubRepo empty on purpose so Orion Store continues downloading from the
    Xposed-Modules-Repo release mirror while displaying the author's real source repo.
    Returns (upstream_resolved, icons_added).
    """
    current = now or datetime.now(timezone.utc)
    cutoff = (current - timedelta(days=max_age_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    stamp = current.strftime("%Y-%m-%dT%H:%M:%SZ")
    cache = _load_cache(cache_path)
    resolved = icons = 0

    to_fetch: list[dict] = []
    for item in items:
        package = item.get("packageName", "")
        if not package:
            continue
        cached = cache.get(package)
        if not isinstance(cached, dict) or (cached.get("checkedAt") or "") < cutoff:
            if len(to_fetch) < max_fetch:
                to_fetch.append(item)

    if to_fetch:
        if max_workers <= 1 or len(to_fetch) == 1:
            results = [
                _enrich_one(item, fetch_text=fetch_text, media_fetcher=media_fetcher, stamp=stamp)
                for item in to_fetch
            ]
        else:
            with ThreadPoolExecutor(max_workers=min(max_workers, len(to_fetch))) as pool:
                results = list(pool.map(
                    lambda it: _enrich_one(it, fetch_text=fetch_text, media_fetcher=media_fetcher, stamp=stamp),
                    to_fetch,
                ))
        # Apply cache updates on the main thread to avoid shared mutable state races.
        for package, entry in results:
            cache[package] = entry

    for item in items:
        package = item.get("packageName", "")
        if not package:
            continue
        cached = cache.get(package)
        if not isinstance(cached, dict):
            continue
        if cached.get("upstream") and not item.get("sourceCode"):
            item["sourceCode"] = cached["upstream"]
            item["repoUrl"] = cached["upstream"]
            resolved += 1
        if cached.get("icon") and not item.get("icon"):
            item["icon"] = cached["icon"]
            icons += 1
        if cached.get("screenshots") and not item.get("screenshots"):
            item["screenshots"] = list(cached["screenshots"])

    _save_cache(cache_path, cache)
    return resolved, icons
