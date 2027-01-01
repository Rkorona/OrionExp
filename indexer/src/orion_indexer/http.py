"""Shared HTTP helpers: consistent User-Agent, HTTPS-only redirects, and size caps."""
from __future__ import annotations

import urllib.error
import urllib.parse
import urllib.request
from typing import Mapping

USER_AGENT = "orion-indexer/0.1"
DEFAULT_MAX_BYTES = 64 * 1024 * 1024


class HttpError(OSError):
    """Raised when an HTTP request violates safety rules or exceeds size limits."""


def validate_url(url: str, *, allowed_schemes: tuple[str, ...] = ("https",)) -> None:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme.lower() not in allowed_schemes or not parsed.hostname:
        raise HttpError(f"unsupported or invalid URL scheme: {url!r}")


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow redirects to non-HTTPS URLs, and drop Authorization cross-host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            target = urllib.parse.urlsplit(newurl)
            if target.scheme.lower() != "https":
                raise urllib.error.HTTPError(
                    newurl, code, "refusing non-HTTPS redirect", headers, fp
                )
            origin = urllib.parse.urlsplit(req.full_url)
            if target.hostname != origin.hostname:
                new.remove_header("Authorization")
        return new


safe_opener = urllib.request.build_opener(SafeRedirect)


def _merge_headers(headers: Mapping[str, str] | None) -> dict[str, str]:
    merged = {"User-Agent": USER_AGENT}
    if headers:
        merged.update(headers)
    return merged


def fetch_bytes(
    url: str,
    *,
    timeout: float = 60.0,
    max_bytes: int = DEFAULT_MAX_BYTES,
    headers: Mapping[str, str] | None = None,
) -> bytes:
    """Download an HTTPS resource with redirect protection and a strict byte limit."""
    validate_url(url)
    request = urllib.request.Request(url, headers=_merge_headers(headers))
    with safe_opener.open(request, timeout=timeout) as response:
        data = response.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HttpError(f"response body exceeds {max_bytes} bytes: {url}")
    return data


def fetch_text(
    url: str,
    *,
    timeout: float = 60.0,
    max_bytes: int = DEFAULT_MAX_BYTES,
    headers: Mapping[str, str] | None = None,
    errors: str = "strict",
) -> str:
    """Download an HTTPS resource as UTF-8 text."""
    return fetch_bytes(url, timeout=timeout, max_bytes=max_bytes, headers=headers).decode("utf-8", errors=errors)


def fetch_head_ok(
    url: str,
    *,
    timeout: float = 10.0,
    headers: Mapping[str, str] | None = None,
    content_type_prefix: str = "image/",
) -> bool:
    """Check whether an HTTPS URL returns 2xx with an expected Content-Type prefix."""
    try:
        validate_url(url)
        request = urllib.request.Request(url, method="HEAD", headers=_merge_headers(headers))
        with safe_opener.open(request, timeout=timeout) as response:
            ctype = response.headers.get("Content-Type", "").lower()
            return 200 <= response.status < 300 and (
                not content_type_prefix or not ctype or ctype.startswith(content_type_prefix)
            )
    except (urllib.error.URLError, OSError, HttpError):
        return False


def fetch_range(
    url: str,
    start: int,
    end: int,
    *,
    timeout: float = 30.0,
    headers: Mapping[str, str] | None = None,
) -> bytes:
    """Fetch an exact byte range from an HTTPS resource."""
    validate_url(url)
    req_headers = _merge_headers(headers)
    req_headers["Range"] = f"bytes={start}-{end}"
    request = urllib.request.Request(url, headers=req_headers)
    with safe_opener.open(request, timeout=timeout) as response:
        if response.status != 206:
            raise OSError(f"range request not honoured (HTTP {response.status})")
        data = response.read(end - start + 1)
    if len(data) != end - start + 1:
        raise OSError("short range response")
    return data
