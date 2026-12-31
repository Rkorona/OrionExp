"""Command line entry point.

Exit codes: 0 success, 2 bad configuration or previous catalog, 3 partial run
(catalog written), 4 failed run (previous catalog left untouched).
"""
from __future__ import annotations

import argparse
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from .config import ConfigError, load_queries, load_repos
from .discovery.media import add_media_metadata
from .discovery.metadata import add_apk_metadata
from .discovery.pipeline import run
from .providers.github import GitHubClient
from .publisher.catalog import CatalogError, build_catalog, load_catalog, load_scan_state, write_json

log = logging.getLogger("orion_indexer")


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be >= 1")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="orion-indexer", description=__doc__.splitlines()[0])
    parser.add_argument("--queries", type=Path, default=Path("queries"), help="query file or directory")
    parser.add_argument("--repos", type=Path, default=Path("repos.txt"), help="hand-picked owner/repo list")
    parser.add_argument("--output", type=Path, default=Path("../dist/catalog/candidates.json"))
    parser.add_argument("--state", type=Path, help="scan state file (default: scan-state.json next to --output)")
    parser.add_argument("--cache-dir", type=Path, default=Path(".cache/http"))
    parser.add_argument("--max-repos", type=_positive, help="cap release lookups in this run")
    parser.add_argument("--max-apk", type=int, default=200, help="most APKs to parse for package names per run")
    parser.add_argument("--max-media", type=int, default=1000, help="most repos to inspect for icons and screenshots per run")
    parser.add_argument("--max-wait", type=float, default=120.0, help="longest rate-limit sleep in seconds")
    parser.add_argument("--include-prereleases", action="store_true")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")

    try:
        queries = load_queries(args.queries)
        manual = load_repos(args.repos)
        previous = load_catalog(args.output)
    except (ConfigError, CatalogError) as exc:
        log.error("%s", exc)
        return 2

    token = os.environ.get("GITHUB_TOKEN") or None
    if not token:
        log.warning("GITHUB_TOKEN is not set: unauthenticated limits are very low")
    client = GitHubClient(token, args.cache_dir, max_wait=args.max_wait)
    state_path = args.state or args.output.with_name("scan-state.json")
    scan_state = load_scan_state(state_path)
    result = run(
        client, queries, previous["apps"] if previous else [],
        include_prereleases=args.include_prereleases, max_repos=args.max_repos,
        scan_state=scan_state,
        manual=manual,
    )
    for error in result.errors:
        log.error("%s", error)
    log.info(
        "scanned=%d added=%d updated=%d removed=%d skipped=%d total=%d requests=%d",
        result.scanned, result.added, result.updated, result.removed,
        result.skipped, len(result.apps), client.requests_made,
    )
    def save_state() -> None:
        try:
            write_json(scan_state, state_path)
        except OSError as exc:  # only affects scheduling order
            log.warning("cannot write scan state: %s", exc)

    if result.partial and result.scanned == 0:
        save_state()
        log.error("nothing was scanned successfully; catalog not written")
        return 4

    parsed, failed = add_apk_metadata(result.apps, limit=args.max_apk)
    log.info("apk metadata: parsed=%d failed=%d", parsed, failed)
    media_checked, media_shots = add_media_metadata(result.apps, limit=args.max_media)
    log.info("media metadata: checked=%d with_screenshots=%d", media_checked, media_shots)

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sources = [
        {"id": q.id, "type": "github_search", "name": q.id, "baseUrl": "https://api.github.com", "enabled": q.enabled}
        for q in queries
    ]
    try:
        write_json(build_catalog(result.apps, sources, now=now), args.output)
    except OSError as exc:
        log.error("cannot write catalog: %s", exc)
        return 4
    save_state()
    log.info("wrote %s", args.output)
    return 3 if result.partial else 0


if __name__ == "__main__":
    raise SystemExit(main())
