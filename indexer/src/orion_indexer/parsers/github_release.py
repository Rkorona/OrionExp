"""Turn GitHub repository + release payloads into AppRecord dictionaries.

Values that cannot be determined are omitted or left empty; nothing is guessed.
"""
from __future__ import annotations

import re

ANDROID_FORMATS = (".apk", ".apks", ".xapk", ".apkm")

# Order matters: x86_64 must be tried (and consumed) before x86.
_ABI_PATTERNS = (
    ("arm64-v8a", r"arm64[-_]?v8a|arm64|aarch64|armv8a?"),
    ("armeabi-v7a", r"armeabi[-_]?v7a|armv7a?|arm32"),
    ("x86_64", r"x86[-_]64|x64"),
    ("x86", r"x86|i686|i386"),
    ("universal", r"universal"),
)
def _token(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![a-z0-9])(?:{pattern})(?![a-z0-9])")


_COMPILED_ABIS = tuple((abi, _token(pattern)) for abi, pattern in _ABI_PATTERNS)


# Dropped when anything else exists: debug builds. See select_release.
_DEBUG = _token(r"debug")
# Never offered. Bare "linux"/"alpine" may be part of an app name, so require a version or arch.
_EXCLUDED = (
    _token(r"(?:alpine|linux)[-_]?(?:3\.\d+|aarch64|arm64|armv7|armhf|x86_64|amd64)"),
)
# Dropped only when the release also has a phone build, so TV/watch-only apps remain.
_OTHER_DEVICE = _token(r"tv|androidtv|watch|wear|wearos")
_SHA256 = re.compile(r"^sha256:([0-9a-fA-F]{64})$")


def asset_format(name: str) -> str | None:
    lower = name.lower()
    return next((suffix[1:] for suffix in ANDROID_FORMATS if lower.endswith(suffix)), None)


def infer_abis(name: str) -> list[str]:
    rest = name.lower()
    found = []
    for abi, regex in _COMPILED_ABIS:
        if regex.search(rest):
            found.append(abi)
            rest = regex.sub(" ", rest)
    return found


def parse_asset(raw: dict) -> dict | None:
    name, url, asset_id = raw.get("name"), raw.get("browser_download_url"), raw.get("id")
    if not isinstance(name, str) or not isinstance(url, str) or not isinstance(asset_id, int):
        return None
    kind = asset_format(name)
    if kind is None or not url.startswith("https://github.com/") or raw.get("state", "uploaded") != "uploaded":
        return None
    size = raw.get("size")
    if not isinstance(size, int) or size <= 0:
        return None
    digest = raw.get("digest")
    match = _SHA256.match(digest) if isinstance(digest, str) else None
    return {
        "id": f"asset:github:{asset_id}",
        "name": name,
        "url": url,
        "format": kind,
        "size": size,
        "abis": infer_abis(name),
        # Upstream digest is recorded, but stays unverified until the file is downloaded.
        "sha256": match.group(1).lower() if match else None,
        "verification": "pending",
    }


def filter_assets(assets: list[dict]) -> list[dict]:
    usable = [a for a in assets if not any(p.search(a["name"].lower()) for p in _EXCLUDED)]
    phone = [a for a in usable if not _OTHER_DEVICE.search(a["name"].lower())]
    usable = phone or usable
    return [a for a in usable if not is_debug(a["name"])] or usable


def is_debug(name: str) -> bool:
    return bool(_DEBUG.search(name.lower()))


def version_from_tag(tag: str) -> str:
    return tag[1:] if re.match(r"^[vV]\d", tag) else tag


def select_release(releases: list[dict], *, include_prereleases: bool) -> tuple[dict, list[dict]] | None:
    """Most recently published non-draft release that carries Android assets."""
    usable = [
        r for r in releases
        if not r.get("draft")
        and (include_prereleases or not r.get("prerelease"))
        and isinstance(r.get("tag_name"), str) and r["tag_name"]
        and isinstance(r.get("published_at"), str)
    ]
    fallback = None  # newest debug-only release, used if no release has a regular build
    for release in sorted(usable, key=lambda r: r["published_at"], reverse=True):
        parsed = [a for raw in release.get("assets") or [] if isinstance(raw, dict) and (a := parse_asset(raw))]
        assets = filter_assets(parsed)
        if not assets:
            continue
        found = release, sorted(assets, key=lambda a: a["name"])
        if not all(is_debug(a["name"]) for a in assets):
            return found
        fallback = fallback or found
    return fallback


def build_record(repo: dict, release: dict, assets: list[dict], *, query_id: str, now: str) -> dict:
    full_name, url = repo["full_name"], repo["html_url"]
    record = {
        "schemaVersion": 1,
        # packageName is unknown until the APK is parsed, so the repo id is the identity.
        "id": f"app:github:{repo['id']}",
        "name": repo.get("name") or full_name,
        "kind": "android_app",
        "updatedAt": now,
        "source": {
            "sourceId": f"github:{full_name}",
            "provider": "github",
            "repository": full_name,
            "repositoryUrl": url,
            "releaseUrl": release.get("html_url") or f"{url}/releases",
        },
        "latestRelease": {
            "tag": release["tag_name"],
            "version": version_from_tag(release["tag_name"]),
            "publishedAt": release["published_at"],
            "prerelease": bool(release.get("prerelease")),
            "assets": assets,
        },
        "verification": {
            "level": "parsed",
            "packageMetadataParsed": False,
            "signerSha256": None,
            "lastCheckedAt": now,
            "riskFlags": ["debug_build"] if all(is_debug(a["name"]) for a in assets) else [],
        },
        "provenance": {
            "discoveryQuery": query_id,
            "discoveredAt": now,
            "attribution": f"Upstream project: {full_name}",
        },
    }
    if description := repo.get("description"):
        record["description"] = description[:1000]
    license_id = (repo.get("license") or {}).get("spdx_id")
    if license_id and license_id != "NOASSERTION":
        record["license"] = license_id
    if topics := repo.get("topics"):
        record["topics"] = sorted(topics)
    if isinstance(repo.get("stargazers_count"), int):
        record["stars"] = repo["stargazers_count"]
    if icon := (repo.get("owner") or {}).get("avatar_url"):
        record["ownerAvatarUrl"] = icon
    return record
