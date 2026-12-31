"""GitHub REST client: ETag cache, bounded retries and rate-limit handling."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from http.client import HTTPException
from pathlib import Path
from typing import Callable, Mapping

log = logging.getLogger(__name__)

API = "https://api.github.com"
MAX_BODY = 16 * 1024 * 1024


class GitHubError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"HTTP {status}: {message}" if status else message)
        self.status = status


class RateLimitExceeded(GitHubError):
    """The limit will not reset within the configured wait budget."""


@dataclass
class Response:
    status: int
    headers: Mapping[str, str]  # lower-case keys
    body: bytes


Transport = Callable[[str, dict[str, str], float], Response]


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Never forward the token to a different host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            target = urllib.parse.urlsplit(newurl)
            if target.scheme != "https" or target.hostname != urllib.parse.urlsplit(req.full_url).hostname:
                new.remove_header("Authorization")
        return new


_opener = urllib.request.build_opener(_SafeRedirect)


def urllib_transport(url: str, headers: dict[str, str], timeout: float) -> Response:
    request = urllib.request.Request(url, headers=headers)
    try:
        with _opener.open(request, timeout=timeout) as raw:
            status, raw_headers, body = raw.status, raw.headers, raw.read(MAX_BODY + 1)
    except urllib.error.HTTPError as exc:
        with exc:
            status, raw_headers, body = exc.code, exc.headers, exc.read(MAX_BODY + 1)
    if len(body) > MAX_BODY:
        raise GitHubError(status, "response body too large")
    return Response(status, {k.lower(): v for k, v in raw_headers.items()}, body)


class GitHubClient:
    def __init__(
        self,
        token: str | None = None,
        cache_dir: Path | None = None,
        *,
        transport: Transport = urllib_transport,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.time,
        timeout: float = 30.0,
        max_retries: int = 3,
        max_wait: float = 120.0,
    ):
        self._token = token
        self._cache_dir = cache_dir
        self._transport = transport
        self._sleep = sleep
        self._clock = clock
        self._timeout = timeout
        self._max_retries = max_retries
        self._max_wait = max_wait
        self._blocked_until: dict[str, float] = {}
        self.requests_made = 0

    # ---- cache ---------------------------------------------------------
    def _cache_path(self, url: str) -> Path | None:
        if self._cache_dir is None:
            return None
        return self._cache_dir / (hashlib.sha256(url.encode()).hexdigest() + ".json")

    def _cache_load(self, url: str) -> dict | None:
        path = self._cache_path(url)
        if path is None:
            return None
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
            return entry if isinstance(entry, dict) and "etag" in entry and "data" in entry else None
        except (OSError, ValueError):
            return None

    def _cache_store(self, url: str, etag: str, data: object) -> None:
        path = self._cache_path(url)
        if path is None:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"etag": etag, "data": data}, handle)
            os.replace(tmp, path)
        except OSError as exc:  # a cache failure must not fail the run
            log.warning("cannot write cache: %s", exc)

    # ---- rate limiting -------------------------------------------------
    def _wait(self, seconds: float) -> None:
        if seconds > self._max_wait:
            raise RateLimitExceeded(429, f"rate limit resets in {int(seconds)}s (max wait {int(self._max_wait)}s)")
        if seconds > 0:
            log.warning("rate limited, sleeping %.0fs", seconds)
            self._sleep(seconds)

    def _limit_delay(self, response: Response) -> float | None:
        """Return the wait in seconds if this response is a rate-limit rejection."""
        if response.status not in (403, 429):
            return None
        retry_after = response.headers.get("retry-after", "")
        if retry_after.isdigit():
            return float(retry_after)
        if response.headers.get("x-ratelimit-remaining") == "0":
            reset = response.headers.get("x-ratelimit-reset", "")
            return max(float(reset) - self._clock(), 0) + 1 if reset.isdigit() else 60.0
        if response.status == 429 or b"rate limit" in response.body.lower():
            return 60.0
        return None

    # ---- requests ------------------------------------------------------
    def get_json(self, path: str, params: Mapping[str, object] | None = None) -> object:
        url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
        bucket = "search" if path.startswith("/search/") else "core"
        cached = self._cache_load(url)
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "orion-indexer/0.1",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        if cached:
            headers["If-None-Match"] = cached["etag"]

        failures = 0
        limited = 0
        while True:
            self._wait(self._blocked_until.get(bucket, 0) - self._clock())
            try:
                self.requests_made += 1
                response = self._transport(url, headers, self._timeout)
            except (OSError, HTTPException) as exc:
                failures += 1
                if failures > self._max_retries:
                    raise GitHubError(0, f"network error: {exc}") from exc
                self._sleep(2 ** (failures - 1))
                continue

            reset = response.headers.get("x-ratelimit-reset", "")
            if response.headers.get("x-ratelimit-remaining") == "0" and reset.isdigit():
                self._blocked_until[bucket] = float(reset) + 1

            delay = self._limit_delay(response)
            if delay is not None:
                limited += 1
                if limited > self._max_retries:
                    raise RateLimitExceeded(response.status, "still rate limited after retries")
                self._blocked_until[bucket] = self._clock() + delay
                self._wait(delay)
                # The wait has happened; do not sleep a second time above.
                self._blocked_until.pop(bucket, None)
                continue

            if response.status == 304 and cached:
                return cached["data"]
            if response.status >= 500:
                failures += 1
                if failures > self._max_retries:
                    raise GitHubError(response.status, "server error")
                self._sleep(2 ** (failures - 1))
                continue
            if response.status != 200:
                raise GitHubError(response.status, response.body[:200].decode("utf-8", "replace"))
            try:
                data = json.loads(response.body)
            except ValueError as exc:
                raise GitHubError(200, "invalid JSON") from exc
            if etag := response.headers.get("etag"):
                self._cache_store(url, etag, data)
            return data

    def search_repositories(self, expression: str, *, sort: str, limit: int) -> list[dict]:
        limit = min(limit, 1000)  # hard cap of the Search API
        per_page = min(limit, 100)
        found: list[dict] = []
        page = 1
        while len(found) < limit:
            data = self.get_json(
                "/search/repositories",
                {"q": expression, "sort": sort, "order": "desc", "per_page": per_page, "page": page},
            )
            if not isinstance(data, dict) or not isinstance(data.get("items"), list):
                raise GitHubError(200, "unexpected search response")
            if data.get("incomplete_results"):
                log.warning("GitHub reported incomplete results for %r", expression)
            found.extend(item for item in data["items"] if isinstance(item, dict))
            if len(data["items"]) < per_page:
                break
            page += 1
        return found[:limit]

    def get_repo(self, full_name: str) -> dict:
        data = self.get_json(f"/repos/{urllib.parse.quote(full_name, safe='/')}")
        if not isinstance(data, dict) or not isinstance(data.get("id"), int):
            raise GitHubError(200, "unexpected repository response")
        return data

    def list_releases(self, full_name: str, *, per_page: int = 10) -> list[dict]:
        owner_repo = urllib.parse.quote(full_name, safe="/")
        data = self.get_json(f"/repos/{owner_repo}/releases", {"per_page": per_page})
        if not isinstance(data, list):
            raise GitHubError(200, "unexpected releases response")
        return [item for item in data if isinstance(item, dict)]
