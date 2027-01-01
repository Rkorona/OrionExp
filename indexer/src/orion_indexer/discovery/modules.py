"""Build the public modules.json: KernelSU registry and GitHub releases -> inspected module ZIPs.

ZIPs are read in memory and never executed. Listing a module is not a safety review.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .. import http
from ..parsers.module_zip import ModuleZipError, inspect_module_zip
from ..providers.github import GitHubClient, GitHubError, RateLimitExceeded
from ..publisher.catalog import write_json

log = logging.getLogger("orion_modules")

REGISTRY = "https://modules.kernelsu.org/"
# (topic, new-project floor, established floor, stars that skip the quality check)
TOPICS = (("kernelsu-module", 3, 10, 50), ("magisk-module", 10, 50, 200))
LOW_STAR_AGE = timedelta(days=365)
MAX_ZIP = 64 * 1024 * 1024
_HOST = "https://github.com/"
MAX_AGE = timedelta(days=730)


def allowed(entry: dict, now: datetime) -> bool:
    """Drop modules without a release in the last two years."""
    published = datetime.fromisoformat(entry["publishedAt"].replace("Z", "+00:00"))
    return now - published <= MAX_AGE


def good_enough(entry: dict, repo: dict, now: datetime) -> bool:
    """Extra bar for repositories below the star threshold."""
    published = datetime.fromisoformat(entry["publishedAt"].replace("Z", "+00:00"))
    return bool(entry["versionCode"] and entry["description"] and repo.get("license")
                and now - published <= LOW_STAR_AGE)


def digest(modules: list[dict]) -> str:
    """Canonical form shared with orionctl: sorted keys, no spaces, raw UTF-8."""
    text = json.dumps({"modules": modules}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


def pick_asset(releases: list[dict]) -> tuple[dict, dict] | None:
    stable = [r for r in releases if not r.get("draft") and not r.get("prerelease") and r.get("published_at")]
    for release in sorted(stable, key=lambda r: r["published_at"], reverse=True):
        zips = [a for a in release.get("assets") or []
                if a.get("name", "").lower().endswith(".zip")
                and str(a.get("browser_download_url", "")).startswith(_HOST)
                and 0 < a.get("size", 0) <= MAX_ZIP]
        if zips:
            rank = lambda a: ("debug" in a["name"].lower(), "arm64" not in a["name"].lower(), a["name"])
            return release, min(zips, key=rank)
    return None


def _id_key(module_id: str) -> str:
    """Normalized module id matching Orion and module_store deduplication."""
    return re.sub(r"[^a-z0-9]", "", module_id.lower())


def download(url: str) -> bytes:
    try:
        return http.fetch_bytes(url, timeout=120.0, max_bytes=MAX_ZIP)
    except http.HttpError as exc:
        raise ModuleZipError(str(exc)) from exc


def build_entry(repo: dict, release: dict, asset: dict, data: bytes) -> dict | None:
    """Return None for ZIPs that are not installable modules."""
    found = inspect_module_zip(data)
    prop = found["moduleProp"]
    if not found["modulePropParsed"] or found["unsafePaths"]:
        return None
    return {
        "id": prop["id"],
        "name": prop.get("name") or repo["name"],
        "version": prop.get("version") or release["tag_name"],
        "versionCode": int(code) if (code := str(prop.get("versionCode", "")).strip()).isdigit() else 0,
        "author": prop.get("author") or repo["full_name"].split("/")[0],
        "description": (prop.get("description") or repo.get("description") or "")[:500],
        "repository": repo["full_name"],
        "stars": repo.get("stargazers_count", 0),
        "publishedAt": release["published_at"],
        "asset": {"id": asset["id"], "url": asset["browser_download_url"],
                  "size": len(data), "sha256": found["sha256"]},
        "riskFlags": found["riskFlags"],
    }


def fetch_json(url: str) -> dict:
    data = json.loads(download(url))
    if not isinstance(data, dict) or data.get("schemaVersion") != 1:
        raise ValueError("unsupported registry schema")
    return data


def registry_entry(summary: dict, detail: dict, fetch) -> dict | None:
    """The newest stable release, verified against the registry's id, size and digest."""
    release = next((r for r in detail["releases"] if not r["prerelease"]), None)
    if release is None:
        return None
    archive = release["zip"]
    if not archive["url"].startswith(_HOST) or not 0 < archive["size"] <= MAX_ZIP:
        return None
    data = fetch(archive["url"])
    found = inspect_module_zip(data)
    if found["sha256"] != archive["sha256"].lower() or len(data) != archive["size"]:
        raise ModuleZipError("ZIP does not match the registry digest")
    if found["moduleProp"].get("id") != summary["id"] or found["unsafePaths"]:
        return None
    return {
        "id": summary["id"],
        "name": summary.get("name") or summary["id"],
        "version": release["version"],
        "versionCode": release["versionCode"],
        "author": ", ".join(a["name"] for a in summary.get("authors") or []),
        "description": (summary.get("summary") or "")[:500],
        "repository": detail["source"]["fullName"],
        "stars": summary.get("stars") or 0,
        "publishedAt": release["publishedAt"],
        "asset": {"url": archive["url"], "size": len(data), "sha256": found["sha256"]},
        "riskFlags": found["riskFlags"],
        "source": "kernelsu",
    }


def registry(previous: list[dict], *, fetch=download, get=fetch_json) -> tuple[list[dict], set[str]]:
    """Entries from the official KernelSU registry, and every module id it has bound."""
    old = {m["id"]: m for m in previous if m.get("source") == "kernelsu"}
    try:
        summaries = get(REGISTRY + "api/v1/modules.json")["modules"]
    except (OSError, ValueError, KeyError, ModuleZipError) as exc:
        log.warning("KernelSU registry: %s; keeping previous entries", exc)
        return list(old.values()), set(old)
    entries, ids = [], set()
    for summary in summaries:
        module_id = summary.get("id", "")
        ids.add(module_id)
        if summary.get("kind", "module") != "module":
            continue
        try:
            cached = old.get(module_id)
            if cached and cached["versionCode"] == summary["stable"]["versionCode"] \
                    and cached["publishedAt"] == summary["stable"]["publishedAt"]:
                entry = {**cached, "stars": summary.get("stars") or 0}
            else:
                if not re.fullmatch(r"[A-Za-z][A-Za-z0-9._-]+", module_id):
                    continue
                entry = registry_entry(summary, get(f"{REGISTRY}api/v1/modules/{module_id}.json"), fetch)
        except (OSError, ValueError, KeyError, TypeError, ModuleZipError) as exc:
            log.warning("%s: %s", module_id, exc)
            entry = old.get(module_id)
        if entry:
            entries.append(entry)
    return entries, ids


def run(client: GitHubClient, previous: list[dict], manual: list[str], *,
        limit: int = 150, fetch=download, get=fetch_json) -> list[dict]:
    official, reserved = registry(previous, fetch=fetch, get=get)
    listed = {m["repository"].lower() for m in official}
    old = {m["repository"]: m for m in previous if m.get("source") != "kernelsu"}
    floors: dict[str, int] = {}  # stars needed to skip the quality check
    repos: dict[str, dict] = {}
    limited = False
    for name in manual:
        if limited:
            log.warning("manual %s: skipped after rate limit", name)
            continue
        try:
            repo = client.get_repo(name)
        except RateLimitExceeded as exc:
            log.warning("manual %s: %s", name, exc)
            limited = True
            continue
        except GitHubError as exc:
            log.warning("manual %s: %s", name, exc)
            continue
        repos[repo["full_name"]] = repo
    searches = []
    for topic, low, minimum, trusted in TOPICS:
        searches.append((topic, f">={minimum}", "stars", trusted))
        # Searched separately: sorted by stars, new projects would never make the limit.
        searches.append((topic, f"{low}..{minimum - 1}", "updated", trusted))
    for topic, stars, sort, trusted in searches:
        if limited:
            break
        query = f"topic:{topic} fork:false archived:false stars:{stars}"
        try:
            found = client.search_repositories(query, sort=sort, limit=limit)
        except RateLimitExceeded as exc:
            log.warning("search %r: %s", query, exc)
            limited = True
            break
        except GitHubError as exc:
            log.warning("search %r: %s", query, exc)
            continue
        for repo in found:
            name = repo["full_name"]
            if name not in repos:
                repos[name] = repo
                floors[name] = trusted

    entries = []
    for name, repo in repos.items():
        if name.lower() in listed:
            continue
        try:
            if limited:
                raise GitHubError(429, "skipped after rate limit")
            picked = pick_asset(client.list_releases(name))
            if picked is None:
                continue
            release, asset = picked
            cached = old.get(name)
            # Records written before versionCode existed are inspected again.
            if cached and "versionCode" in cached and cached["asset"].get("id") == asset["id"]:
                entry = {**cached, "stars": repo.get("stargazers_count", 0)}
            else:
                entry = build_entry(repo, release, asset, fetch(asset["browser_download_url"]))
        except RateLimitExceeded as exc:
            log.warning("%s: %s", name, exc)
            limited = True
            entry = old.get(name)
        except (GitHubError, ModuleZipError, OSError, KeyError) as exc:
            log.warning("%s: %s", name, exc)
            entry = old.get(name)  # keep the last good record
        now = datetime.now(timezone.utc)
        if entry and repo.get("stargazers_count", 0) < floors.get(name, 0) and not good_enough(entry, repo, now):
            entry = None
        if entry and allowed(entry, now):
            entries.append(entry)

    # One entry per normalized module id. The registry binds an id to a repository, so nobody else
    # may claim it; among the rest the most starred repository wins.
    reserved_keys = {_id_key(mid) for mid in reserved}
    entries = [e for e in entries if _id_key(e["id"]) not in reserved_keys]
    entries += [e for e in official if allowed(e, datetime.now(timezone.utc))]
    unique: dict[str, dict] = {}
    for entry in sorted(entries, key=lambda e: (-e["stars"], e["repository"])):
        unique.setdefault(_id_key(entry["id"]), entry)
    return list(unique.values())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build modules.json")
    parser.add_argument("--output", type=Path, default=Path("../dist/catalog/modules.json"))
    parser.add_argument("--repos", type=Path, default=Path("module-repos.txt"))
    parser.add_argument("--limit", type=int, default=150, help="repositories per search query")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    previous = []
    if args.output.exists():
        previous = json.loads(args.output.read_text(encoding="utf-8"))["modules"]
    manual = []
    if args.repos.exists():
        lines = args.repos.read_text(encoding="utf-8").splitlines()
        manual = [line.strip() for line in lines if line.strip() and not line.startswith("#")]
    client = GitHubClient(os.environ.get("GITHUB_TOKEN"), max_wait=300)
    try:
        modules = run(client, previous, manual, limit=args.limit)
    except GitHubError as exc:
        log.error("%s; nothing written", exc)
        return 2
    if not modules:
        log.error("no modules found; nothing written")
        return 2
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json({
        "schemaVersion": 1,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "modules": modules,
        "manifest": {"sha256": digest(modules)},
    }, args.output)
    log.info("modules=%d", len(modules))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
