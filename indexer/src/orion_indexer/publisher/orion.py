"""Merge the official Orion catalog with our candidates into a Developer Config pair.

Output is config.json + apps.json. No mirror.json: Orion (checked at 26afcfb) refreshes
with withMirror=false, shows extension cards from the apps.json fields and asks the
repository host for release history when an app is opened.
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import subprocess
import urllib.request
import zipfile
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

from .. import http
from ..providers import fdroid, fdroid_verify, lsposed
from . import categories
from .catalog import CatalogError, load_catalog, write_json

log = logging.getLogger("orion_aggregate")

OFFICIAL_APPS = "https://raw.githubusercontent.com/RookieEnough/Orion-Data/data/apps.json"
OFFICIAL_CONFIG = "https://raw.githubusercontent.com/RookieEnough/Orion-Data/main/config.json"
OFFICIAL_NOTICE = "https://raw.githubusercontent.com/RookieEnough/Orion-Data/main/NOTICE.md"
OFFICIAL_LICENSE = "https://raw.githubusercontent.com/RookieEnough/Orion-Data/main/LICENSE"
ATTRIBUTION = """# Orion Expansion catalog

Modified version of the Orion-Data catalog, generated {date}. Not affiliated with or
endorsed by Orion Store.

- Original data: Copyright (C) 2025-2026 RookieEnough (RookieZ), GPL-3.0
- Orion Store: https://github.com/RookieEnough/Orion-Store
- Orion-Data: https://github.com/RookieEnough/Orion-Data
- Changes: {added} entries with ids starting "oe-gh-" were appended to apps.json;
  optional variant files also include "oe-fd-" and/or "oe-lsp-" entries. The app
  list address and announcement in config.json were changed. Official app entries
  are unmodified.

This catalog is distributed under GPL-3.0, see LICENSE. The apps it links to keep their
own licenses.
{sources}"""
NOTE = "Includes Orion Expansion entries (discovered automatically, not reviewed by Orion). Official data: RookieEnough/Orion-Data."

_ARCH = {"arm64-v8a": "ARMv8a", "armeabi-v7a": "ARMv7a", "x86_64": "x86_64", "x86": "x86"}
_ORDER = ["ARMv8a", "Universal", "ARMv7a", "x86_64", "x86"]
_HOST_PREFIX = "https://github.com/"


def fetch_text(source: str) -> str:
    """Read a local file or an https URL."""
    if source.startswith("https://"):
        return http.fetch_text(source, timeout=60.0)
    if source.startswith("http://"):
        raise ValueError(f"insecure http:// URL is not allowed: {source}")
    return Path(source).read_text(encoding="utf-8")


def fetch_json(source: str) -> object:
    return json.loads(fetch_text(source))


def _repo_key(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    path = value.strip().removeprefix(_HOST_PREFIX).strip("/")
    parts = path.split("/")
    if "://" in path or len(parts) < 2:
        return None
    return f"{parts[0]}/{parts[1].removesuffix('.git')}".lower()


def _size(count: int) -> str:
    return f"{count / 1024 ** 2:.1f} MB"


# Minimum share of official entries with a non-empty string in each field. Set below what
# upstream had on 2026-12-31, so normal edits pass but a rename or type change does not.
_REQUIRED = {"id": 0.99, "name": 0.99, "platform": 0.99, "version": 0.99, "category": 0.99,
             "downloadUrl": 0.9, "githubRepo": 0.6, "repoUrl": 0.6, "packageName": 0.6}


def check_official(apps: object, config: object) -> None:
    """Refuse to publish on top of an upstream format we no longer understand."""
    if not isinstance(apps, list) or not apps or not all(isinstance(a, dict) for a in apps):
        raise CatalogError("official apps.json is not a non-empty list of objects")
    for field, minimum in _REQUIRED.items():
        share = sum(isinstance(a.get(field), str) and bool(a[field]) for a in apps) / len(apps)
        if share < minimum:
            raise CatalogError(f"official schema changed: '{field}' is a string in only {share:.0%} of entries")
    if not isinstance(config, dict) or not isinstance(config.get("appsJsonUrl"), str) or not config["appsJsonUrl"]:
        raise CatalogError("official config.json has no appsJsonUrl")
    if not isinstance(config.get("announcement", ""), (str, type(None))):
        raise CatalogError("official config.json announcement is not a string")


DEBUG_PREFIX = "[Debug build: updates may require reinstalling]"


def strip_debug_entries(apps: list[dict]) -> list[dict]:
    """Keep all official entries and drop expansion entries marked as debug-only."""
    return [
        app for app in apps
        if not (
            str(app.get("id", "")).startswith(("oe-gh-", "oe-lsp-"))
            and str(app.get("description", "")).startswith(DEBUG_PREFIX)
        )
    ]


def append_fdroid(merged: list[dict], items: list[dict], *, skipped: list[dict] | None = None) -> int:
    """Append F-Droid items whose package and source repository are not listed yet."""
    packages = {app["packageName"]: app.get("id") for app in merged if app.get("packageName")}
    repos = {key: app.get("id") for app in merged for field in ("githubRepo", "repoUrl", "sourceCode")
             if (key := _repo_key(app.get(field)))}
    added = 0
    for item in items:
        item = dict(item)
        source = _repo_key(item.pop("sourceCode", None))
        package = item["packageName"]
        if package in packages or source in repos:
            if skipped is not None:
                skipped.append({"packageName": package, "reason": "fdroid_duplicate",
                                "matchedId": packages.get(package) or repos[source]})
            continue
        merged.append(item)
        packages[package] = item["id"]
        if source:
            repos[source] = item["id"]
        added += 1
    return added


def fetch_lsposed(source: str) -> list[dict]:
    """A local file, or the official list with its backup."""
    for url in (source,) if source else lsposed.URLS:
        try:
            modules = fetch_json(url)
            if not isinstance(modules, list) or not modules:
                raise ValueError("not a module list")
            return modules
        except (OSError, ValueError) as exc:
            error = exc
    raise error


def to_app_item(record: dict) -> dict:
    release, repo = record["latestRelease"], record["source"]["repository"]
    variants = []
    for asset in release["assets"]:
        abis = asset["abis"]
        variants.append({
            "arch": _ARCH.get(abis[0], "Universal") if len(abis) == 1 else "Universal",
            "url": asset["url"],
            "size": asset["size"],
            "name": asset["name"],
            "date": release["publishedAt"],
            "id": int(asset["id"].rsplit(":", 1)[1]),
        })
    variants.sort(key=lambda v: (_ORDER.index(v["arch"]), v["name"]))
    media = record.get("media") or {}
    item = {
        "id": "oe-gh-" + record["id"].rsplit(":", 1)[1],
        "name": record["name"],
        "description": record.get("description", ""),
        "icon": media.get("icon", ""),
        "author": repo.split("/")[0],
        "category": categories.from_github(
            record["name"], record.get("description", ""), record.get("topics", [])),
        "platform": "Android",
        "githubRepo": repo,
        "repoUrl": record["source"]["repositoryUrl"],
        "version": release["version"],
        "latestVersion": release["version"],
        "downloadUrl": variants[0]["url"],
        "size": _size(variants[0]["size"]),
        "variants": variants,
    }
    if media.get("screenshots"):
        item["screenshots"] = list(media["screenshots"])
    if "debug_build" in record.get("verification", {}).get("riskFlags", []):
        item["description"] = (f"{DEBUG_PREFIX} " + item["description"]).strip()
    apk = record.get("apk", {})
    if apk.get("packageName"):
        item["packageName"] = apk["packageName"]
        # Orion compares against the installed versionName, so prefer it over the tag.
        if apk.get("versionName"):
            item["version"] = item["latestVersion"] = apk["versionName"]
    if "license" in record:
        item["license"] = record["license"]
    return item


def merge(official: list[dict], records: list[dict], *, min_stars: int,
          skipped: list[dict] | None = None) -> tuple[list[dict], dict[str, int]]:
    """Official entries stay untouched and first; ours are only appended."""
    # Both maps point at the id of the entry that claimed the repository or package.
    known = {key: app.get("id") for app in official for field in ("githubRepo", "repoUrl")
             if (key := _repo_key(app.get(field)))}
    stats = {"official": len(official), "added": 0, "duplicate": 0, "low_stars": 0}
    packages = {app["packageName"]: app.get("id") for app in official if app.get("packageName")}
    merged = list(official)
    # Most starred first, so it wins when several repositories ship the same package.
    for record in sorted(records, key=lambda r: -r.get("stars", 0)):
        package = record.get("apk", {}).get("packageName")
        repo = _repo_key(record["source"]["repository"])
        if repo in known or package in packages:
            stats["duplicate"] += 1
            if skipped is not None:
                by_repo = repo in known
                skipped.append({"repository": record["source"]["repository"], "packageName": package,
                                "reason": "repository" if by_repo else "package",
                                "matchedId": known[repo] if by_repo else packages[package]})
        elif record.get("stars", 0) < min_stars and record.get("provenance", {}).get("discoveryQuery") != "manual":
            stats["low_stars"] += 1
        else:
            merged.append(to_app_item(record))
            if package:
                packages[package] = merged[-1]["id"]
            if repo:
                known[repo] = merged[-1]["id"]
            stats["added"] += 1
    return merged, stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="orion-aggregate", description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", required=True, help="https directory where the output will be hosted")
    parser.add_argument("--catalog", type=Path, default=Path("../dist/catalog/candidates.json"))
    parser.add_argument("--official-apps", default=OFFICIAL_APPS, help="URL or file")
    parser.add_argument("--official-config", default=OFFICIAL_CONFIG, help="URL or file")
    parser.add_argument("--official-notice", default=OFFICIAL_NOTICE, help="URL or file")
    parser.add_argument("--official-license", default=OFFICIAL_LICENSE, help="URL or file")
    parser.add_argument("--output-dir", type=Path, default=Path("../dist/orion"))
    parser.add_argument("--min-stars", type=int, default=3)
    parser.add_argument("--fdroid", action="append", default=[], metavar="NAME[=FILE]",
                        help=f"also append an F-Droid repository ({', '.join(fdroid.REPOS)}); repeatable")
    parser.add_argument("--lsposed", nargs="?", const="", metavar="FILE",
                        help="also append the LSPosed module repository")
    parser.add_argument("--lsposed-cache", type=Path,
                        help="cache file for LSPosed upstream repo/media enrichment")
    parser.add_argument("--lsposed-max-enrich", type=int, default=1500,
                        help="maximum LSPosed modules to inspect for upstream repos and icons per run")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if not args.base_url.startswith("https://"):
        parser.error("--base-url must start with https://")

    try:
        catalog = load_catalog(args.catalog)
        if catalog is None:
            raise CatalogError(f"{args.catalog}: not found")
        official = fetch_json(args.official_apps)
        config = fetch_json(args.official_config)
        notice = fetch_text(args.official_notice)
        license_text = fetch_text(args.official_license)
        check_official(official, config)
        extra = []
        for spec in args.fdroid:
            name, _, source = spec.partition("=")
            if name not in fdroid.REPOS:
                raise CatalogError(f"unknown F-Droid repository '{name}' (expected one of: {', '.join(fdroid.REPOS)})")
            # A local file is for testing and is trusted as is.
            index = fetch_json(source) if source else fdroid_verify.fetch_index(name, fdroid.REPOS[name][1])
            items = fdroid.to_items(index, name)
            if not items:
                raise CatalogError(f"{name}: index yielded no apps")
            extra.append((name, items))
        if args.lsposed is not None:
            items = lsposed.to_items(fetch_lsposed(args.lsposed))
            if not items:
                raise CatalogError("lsposed: list yielded no apps")
            # Enrich only when fetching live (or when a cache path is explicitly provided),
            # keeping offline local-file tests fast and network-free.
            if args.lsposed == "" or args.lsposed_cache is not None:
                cache_path = args.lsposed_cache or (args.output_dir / "catalog" / "lsposed-cache.json")
                resolved, icons = lsposed.enrich_items(items, cache_path=cache_path, max_fetch=args.lsposed_max_enrich)
                log.info("lsposed enrichment: upstream_resolved=%d icons_added=%d", resolved, icons)
            extra.append(("lsposed", items))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, zipfile.BadZipFile, CatalogError) as exc:
        log.error("%s; nothing written", exc)
        return 2

    skipped: list[dict] = []
    apps, stats = merge(official, catalog["apps"], min_stars=args.min_stars, skipped=skipped)
    # One catalog per combination of optional repositories, so the Bridge can switch them
    # on and off. apps.json itself stays without them.
    variants = {}
    extra.sort(key=lambda pair: [*fdroid.REPOS, "lsposed"].index(pair[0]))
    for size in range(1, len(extra) + 1):
        for combo in combinations(extra, size):
            merged = list(apps)
            for name, items in combo:
                count = append_fdroid(merged, items)
                log.info("%s: %s added=%d", "+".join(n for n, _ in combo), name, count)
            variants["apps-" + "-".join(n for n, _ in combo)] = merged
    # Keep the official notices, links and storefront; only redirect the app list.
    config = {k: v for k, v in config.items() if k != "mirrorJsonUrl"}
    config["appsJsonUrl"] = args.base_url.rstrip("/") + "/apps.json"
    config["announcement"] = "\n\n".join(filter(None, [NOTE, config.get("announcement")]))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    # Attribution goes first, so the data is never written without it.
    readme = ATTRIBUTION.format(date=datetime.now(timezone.utc).date(), added=stats["added"], sources="".join(
        f"\nEntries with ids starting \"{'oe-lsp-' if name == 'lsposed' else 'oe-fd-'}\" in the apps-*{name}* files "
        f"come from {lsposed.SOURCE if name == 'lsposed' else fdroid.REPOS[name][1]}\n" for name, _ in extra))
    for name, text in (("README.md", readme), ("NOTICE.md", notice), ("LICENSE", license_text)):
        (args.output_dir / name).write_text(text, encoding="utf-8")
    write_json(apps, args.output_dir / "apps.json")
    write_json(strip_debug_entries(apps), args.output_dir / "apps-nodebug.json")
    for name, merged in variants.items():
        write_json(merged, args.output_dir / f"{name}.json")
        write_json(strip_debug_entries(merged), args.output_dir / f"{name}-nodebug.json")
    write_json(config, args.output_dir / "config.json")
    write_json({"stats": stats, "duplicates": skipped}, args.output_dir / "dedupe-report.json")
    log.info("official=%(official)d added=%(added)d duplicate=%(duplicate)d low_stars=%(low_stars)d", stats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
