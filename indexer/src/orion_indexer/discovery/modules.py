"""Build the public modules.json: GitHub releases -> inspected module ZIPs.

ZIPs are read in memory and never executed. Listing a module is not a safety review.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..parsers.module_zip import ModuleZipError, inspect_module_zip
from ..providers.github import GitHubClient, GitHubError, RateLimitExceeded
from ..publisher.catalog import write_json

log = logging.getLogger("orion_modules")

QUERIES = (
    "topic:kernelsu-module fork:false archived:false stars:>=50",
    "topic:magisk-module fork:false archived:false stars:>=200",
)
MAX_ZIP = 64 * 1024 * 1024
_HOST = "https://github.com/"
MAX_AGE = timedelta(days=730)


def allowed(entry: dict, now: datetime) -> bool:
    """Drop modules without a release in the last two years."""
    published = datetime.fromisoformat(entry["publishedAt"].replace("Z", "+00:00"))
    return now - published <= MAX_AGE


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


def download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "orion-indexer/0.1"})
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read(MAX_ZIP + 1)
    if len(data) > MAX_ZIP:
        raise ModuleZipError("ZIP is too large")
    return data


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


def run(client: GitHubClient, previous: list[dict], manual: list[str], *,
        limit: int = 150, fetch=download) -> list[dict]:
    old = {m["repository"]: m for m in previous}
    repos: dict[str, dict] = {}
    for name in manual:
        repo = client.get_repo(name)
        repos[repo["full_name"]] = repo
    for query in QUERIES:
        for repo in client.search_repositories(query, sort="stars", limit=limit):
            repos.setdefault(repo["full_name"], repo)

    entries = []
    for name, repo in repos.items():
        try:
            picked = pick_asset(client.list_releases(name))
            if picked is None:
                continue
            release, asset = picked
            cached = old.get(name)
            # Records written before versionCode existed are inspected again.
            if cached and "versionCode" in cached and cached["asset"]["id"] == asset["id"]:
                entry = {**cached, "stars": repo.get("stargazers_count", 0)}
            else:
                entry = build_entry(repo, release, asset, fetch(asset["browser_download_url"]))
        except RateLimitExceeded:
            raise
        except (GitHubError, ModuleZipError, OSError, KeyError) as exc:
            log.warning("%s: %s", name, exc)
            entry = old.get(name)  # keep the last good record
        if entry and allowed(entry, datetime.now(timezone.utc)):
            entries.append(entry)

    # One entry per module id; the most starred repository wins.
    unique: dict[str, dict] = {}
    for entry in sorted(entries, key=lambda e: (-e["stars"], e["repository"])):
        unique.setdefault(entry["id"], entry)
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
