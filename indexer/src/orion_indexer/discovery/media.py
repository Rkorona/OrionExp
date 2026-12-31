"""Extract real app icon and screenshot URLs from Fastlane metadata and README.md.

Uses raw.githubusercontent.com (no GitHub REST API quota) and never falls back
to the repository owner's GitHub avatar.
"""
from __future__ import annotations

import logging
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Callable
from urllib.parse import urljoin, urlparse

log = logging.getLogger(__name__)

MAX_SCREENSHOTS = 8
MAX_README_BYTES = 512 * 1024
USER_AGENT = "orion-indexer/0.1"

# Ordered icon paths aligned with Orion-Store's official submission detector.
ICON_PATHS = (
    "fastlane/metadata/android/en-US/images/icon.png",
    "metadata/en-US/images/icon.png",
    "fastlane/metadata/android/en-GB/images/icon.png",
    "app/src/main/ic_launcher-playstore.png",
    "app/src/main/res/mipmap-xxxhdpi/ic_launcher.png",
    "app/src/main/res/mipmap-xxxhdpi/ic_launcher.webp",
    "app/src/main/res/mipmap-xxxhdpi/ic_launcher_round.png",
    "app/src/main/res/mipmap-xxhdpi/ic_launcher.png",
    "app/src/main/res/mipmap-xxhdpi/ic_launcher.webp",
    "android/app/src/main/res/mipmap-xxxhdpi/ic_launcher.png",
)

_LOOKS_LIKE_SHOT_RE = re.compile(r"screen|shot|preview|demo|showcase|phone|mockup|ui|light|dark", re.IGNORECASE)

_MD_IMAGE_RE = re.compile(r"!\[(?P<alt>[^\]]*)\]\((?P<url>[^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")
_HTML_IMG_RE = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
_ATTR_SRC_RE = re.compile(r"\bsrc\s*=\s*(?:[\"']([^\"']+)[\"']|([^\s>]+))", re.IGNORECASE)
_ATTR_ALT_RE = re.compile(r"\balt\s*=\s*(?:[\"']([^\"']*)[\"']|([^\s>]+))", re.IGNORECASE)

_IGNORED_SUBSTRINGS = (
    "shields.io",
    "badgen.net",
    "badge",
    "star-history",
    "ko-fi",
    "buymeacoffee",
    "liberapay",
    "opencollective",
    "paypal",
    "sponsor",
    "trendshift",
    "github-readme-stats",
    "readme-typing-svg",
    "travis-ci",
    "codecov",
    "coveralls",
    "jitpack",
    "f-droid.org/badge",
    "fdroid-badge",
    "get-it-on",
    "google-play-badge",
    "play.google.com/intl",
    "izzyondroid",
    "avatars.githubusercontent.com",
    "socialify.git.ci",
    "contrib.rocks",
    "img.shields",
    "visitor-badge",
    "hits.seeyoufarm",
    "api.star-history",
)
_IMAGE_EXT_OK = (".png", ".jpg", ".jpeg", ".webp")
_ICON_KEYWORDS = ("icon", "logo", "ic_launcher", "app_icon", "appicon")


def _normalize_url(raw: str, repo: str, ref: str = "HEAD") -> str | None:
    url = raw.strip().strip("<>")
    if not url or url.startswith("data:") or url.startswith("#"):
        return None
    if url.startswith("//"):
        url = "https:" + url
    elif not re.match(r"^https?://", url, re.IGNORECASE):
        base = f"https://raw.githubusercontent.com/{repo}/{ref}/"
        url = urljoin(base, url.lstrip("/"))
    if url.startswith("http://"):
        return None

    # Convert GitHub blob/raw web URLs to direct raw.githubusercontent.com links.
    parsed = urlparse(url)
    if parsed.netloc == "github.com":
        parts = parsed.path.strip("/").split("/")
        if len(parts) >= 5 and parts[2] in {"blob", "raw"}:
            owner, name, _, branch = parts[:4]
            rest = "/".join(parts[4:])
            url = f"https://raw.githubusercontent.com/{owner}/{name}/{branch}/{rest}"
    elif parsed.netloc == "raw.githubusercontent.com":
        pass
    return url


def _is_ignored(url: str, alt: str) -> bool:
    lower_url = url.lower()
    lower_alt = alt.lower()
    if any(token in lower_url for token in _IGNORED_SUBSTRINGS):
        return True
    if any(token in lower_alt for token in ("badge", "sponsor", "donate", "build status", "license", "release")):
        return True
    path = urlparse(lower_url).path
    if path.endswith(".svg") or path.endswith(".gif"):
        return True
    # Allow GitHub user-attachments / asset URLs that have no file extension.
    if "github.com/user-attachments/" in lower_url or "user-images.githubusercontent.com/" in lower_url:
        return False
    if path and "." in path.rsplit("/", 1)[-1]:
        return not path.endswith(_IMAGE_EXT_OK)
    return False


def _is_icon_candidate(url: str, alt: str) -> bool:
    lower_alt = alt.lower()
    filename = urlparse(url.lower()).path.rsplit("/", 1)[-1]
    return any(k in lower_alt or k in filename for k in _ICON_KEYWORDS)


def extract_media_from_readme(readme: str, repo: str, *, ref: str = "HEAD") -> tuple[str, list[str]]:
    """Return (icon_url, screenshot_urls) parsed from a repository README."""
    candidates: list[tuple[str, str]] = []
    for match in _MD_IMAGE_RE.finditer(readme):
        candidates.append((match.group("alt"), match.group("url")))
    for tag_match in _HTML_IMG_RE.finditer(readme):
        tag = tag_match.group(0)
        src_match = _ATTR_SRC_RE.search(tag)
        if not src_match:
            continue
        alt_match = _ATTR_ALT_RE.search(tag)
        alt = (alt_match.group(1) or alt_match.group(2) or "") if alt_match else ""
        src = src_match.group(1) or src_match.group(2) or ""
        candidates.append((alt, src))

    icon = ""
    named_shots: list[str] = []
    other_shots: list[str] = []
    seen: set[str] = set()

    for alt, raw_url in candidates:
        url = _normalize_url(raw_url, repo, ref=ref)
        if not url or url in seen or _is_ignored(url, alt):
            continue
        seen.add(url)
        if not icon and _is_icon_candidate(url, alt) and "banner" not in url.lower():
            icon = url
            continue
        filename = urlparse(url.lower()).path.rsplit("/", 1)[-1]
        if _LOOKS_LIKE_SHOT_RE.search(filename) or _LOOKS_LIKE_SHOT_RE.search(alt):
            named_shots.append(url)
        else:
            other_shots.append(url)

    return icon, (named_shots + other_shots)[:MAX_SCREENSHOTS]


def _default_exists(url: str, timeout: float = 10.0) -> bool:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = resp.headers.get("Content-Type", "").lower()
            return 200 <= resp.status < 300 and (not ctype or ctype.startswith("image/"))
    except (urllib.error.URLError, OSError):
        return False


def _default_fetch_text(url: str, timeout: float = 15.0) -> str | None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            return resp.read(MAX_README_BYTES).decode("utf-8", errors="replace")
    except (urllib.error.URLError, OSError):
        return None


def fetch_repo_media(
    repo: str,
    *,
    exists: Callable[[str], bool] = _default_exists,
    fetch_text: Callable[[str], str | None] = _default_fetch_text,
) -> dict[str, object]:
    """Fetch icon (aligned with Orion-Store paths) and README screenshots for owner/repo."""
    icon = ""
    for rel in ICON_PATHS:
        candidate = f"https://raw.githubusercontent.com/{repo}/HEAD/{rel}"
        if exists(candidate):
            icon = candidate
            break

    readme = fetch_text(f"https://raw.githubusercontent.com/{repo}/HEAD/README.md")
    if readme is None:
        readme = fetch_text(f"https://raw.githubusercontent.com/{repo}/HEAD/readme.md")

    readme_icon = ""
    screenshots: list[str] = []
    if readme:
        readme_icon, screenshots = extract_media_from_readme(readme, repo)
    if not icon:
        icon = readme_icon

    return {
        "repo": repo,
        "icon": icon,
        "screenshots": screenshots,
        "checkedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def add_media_metadata(
    records: list[dict],
    *,
    limit: int,
    fetcher: Callable[[str], dict[str, object]] = fetch_repo_media,
) -> tuple[int, int]:
    """Populate record['media'] for up to `limit` records not yet inspected."""
    checked = with_shots = 0
    for record in records:
        repo = record["source"]["repository"]
        if record.get("media", {}).get("repo") == repo:
            continue
        if checked >= limit:
            break
        checked += 1
        try:
            media = fetcher(repo)
        except OSError as exc:
            log.warning("%s: media fetch failed: %s", repo, exc)
            continue
        record["media"] = media
        if media.get("screenshots"):
            with_shots += 1
    return checked, with_shots
