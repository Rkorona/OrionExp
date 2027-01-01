"""Search -> releases -> records, merged incrementally with the previous catalog."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from ..config import Query
from ..parsers.github_release import build_record, select_release
from ..providers.github import GitHubClient, GitHubError, RateLimitExceeded
from ..publisher.catalog import record_errors

log = logging.getLogger(__name__)


@dataclass
class Result:
    apps: list[dict]
    scanned: int = 0
    added: int = 0
    updated: int = 0
    removed: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def partial(self) -> bool:
        return bool(self.errors)


def _discover(client: GitHubClient, queries: list[Query], now: datetime, result: Result) -> dict[int, tuple[dict, str]]:
    repos: dict[int, tuple[dict, str]] = {}
    for query in queries:
        if not query.enabled:
            continue
        expression = query.expression
        if query.pushed_within_days:
            expression += f" pushed:>={(now - timedelta(days=query.pushed_within_days)).date()}"
        try:
            items = client.search_repositories(expression, sort=query.sort, limit=query.max_results)
        except RateLimitExceeded as exc:
            result.errors.append(f"query {query.id}: {exc}")
            break
        except GitHubError as exc:
            result.errors.append(f"query {query.id}: {exc}")
            continue
        for repo in items:
            if isinstance(repo.get("id"), int) and repo.get("full_name") and repo.get("html_url"):
                repos.setdefault(repo["id"], (repo, query.id))  # first query wins
        log.info("query %s: %d repositories", query.id, len(items))
    return repos


def _good_new(repo: dict, release: dict, now: datetime) -> bool:
    """New projects need a license, a description and a release within a year."""
    cutoff = (now - timedelta(days=365)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return bool(repo.get("license") and repo.get("description") and release["published_at"] >= cutoff)


def run(
    client: GitHubClient,
    queries: list[Query],
    previous: list[dict],
    *,
    include_prereleases: bool = False,
    max_repos: int | None = None,
    max_new: int = 100,
    now: datetime | None = None,
    scan_state: dict[str, str] | None = None,
    manual: list[str] | None = None,
) -> Result:
    """scan_state maps repo id -> last attempt time and is updated in place."""
    now = now or datetime.now(timezone.utc)
    scan_state = {} if scan_state is None else scan_state
    stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    # Start from the last good data; only a successful scan may change or remove an entry.
    records = {record["id"]: record for record in previous}
    result = Result(apps=[])
    repos = _discover(client, queries, now, result)
    picked = []  # always scanned, outside the max_repos cap
    for full_name in manual or []:
        try:
            repo = client.get_repo(full_name)
        except GitHubError as exc:
            result.errors.append(f"{full_name}: {exc}")
            continue
        repos.pop(repo["id"], None)
        picked.append((repo["id"], (repo, "manual")))

    # Never-seen and least recently checked repositories go first, so a capped or
    # rate-limited run makes progress across successive executions.
    # Repositories without a record (no APK, archived, ...) are tracked in scan_state,
    # otherwise they would look never-seen forever and use up the capped slots.
    def age(item: tuple[int, tuple[dict, str]]) -> str:
        if checked := scan_state.get(str(item[0])):
            return checked
        old = records.get(f"app:github:{item[0]}")
        return old["verification"]["lastCheckedAt"] if old else ""

    pending = sorted(repos.items(), key=age)
    # New projects rotate in their own quota so they cannot starve established ones.
    new_ids = {q.id for q in queries if q.new_projects}
    new = [item for item in pending if item[1][1] in new_ids][:max_new]
    pending = [item for item in pending if item[1][1] not in new_ids]
    if max_repos is not None:
        pending = pending[:max_repos]
    pending += new
    pending = picked + pending

    for repo_id, (repo, query_id) in pending:
        key = f"app:github:{repo_id}"
        if repo.get("archived") or repo.get("disabled") or repo.get("private"):
            result.removed += records.pop(key, None) is not None
            result.skipped += 1
            scan_state[str(repo_id)] = stamp
            continue
        try:
            releases = client.list_releases(repo["full_name"])
        except RateLimitExceeded as exc:
            result.errors.append(f"stopped at {repo['full_name']}: {exc}")
            break
        except GitHubError as exc:
            scan_state[str(repo_id)] = stamp
            if exc.status in (404, 451):
                result.removed += records.pop(key, None) is not None
                result.skipped += 1
            else:
                result.errors.append(f"{repo['full_name']}: {exc}")
            continue
        result.scanned += 1
        scan_state[str(repo_id)] = stamp
        try:
            selected = select_release(releases, include_prereleases=include_prereleases)
            if selected is not None and query_id in new_ids and not _good_new(repo, selected[0], now):
                selected = None
            if selected is None:
                result.removed += records.pop(key, None) is not None
                result.skipped += 1
                continue
            record = build_record(repo, *selected, query_id=query_id, now=stamp)
            old = records.get(key)
            if old:
                record["provenance"]["discoveredAt"] = old["provenance"]["discoveredAt"]
                if query_id != "manual":
                    record["provenance"]["discoveryQuery"] = old["provenance"]["discoveryQuery"]
                if apk := old.get("apk"):
                    if any(a["id"] == apk["assetId"] for a in record["latestRelease"]["assets"]):
                        record["apk"] = apk
                        record["verification"]["packageMetadataParsed"] = "packageName" in apk
                if old["latestRelease"] == record["latestRelease"]:
                    record["updatedAt"] = old["updatedAt"]
            problems = record_errors(record)
        except (KeyError, TypeError, AttributeError) as exc:
            problems = [f"malformed upstream data: {exc!r}"]
        if problems:
            result.errors.append(f"{repo['full_name']}: {'; '.join(problems[:3])}")
            continue
        result.added += old is None
        result.updated += old is not None and old["latestRelease"] != record["latestRelease"]
        records[key] = record

    result.apps = list(records.values())
    return result
