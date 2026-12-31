"""Adapters for Magisk Alt Repo JSON (v1/v2), KernelSU, and APatch module sources."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


class ModuleRepoError(Exception):
    """Raised when a module repository payload does not match supported formats."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _build_record(
    *,
    module_id: str,
    name: str,
    description: str | None,
    framework: list[str],
    provider: str,
    source_id: str,
    repository: str | None,
    repository_url: str | None,
    version: str | None,
    zip_url: str | None,
    sha256: str | None = None,
    size: int | None = None,
    published_at: str | None = None,
    discovered_at: str | None = None,
) -> dict[str, Any]:
    assets = []
    if zip_url:
        asset_name = zip_url.rstrip("/").split("/")[-1] or f"{module_id}.zip"
        assets.append({
            "name": asset_name,
            "url": zip_url,
            "format": "module_zip",
            "size": size,
            "sha256": sha256,
        })
    return {
        "schemaVersion": 1,
        "id": f"module:{provider}:{module_id}",
        "moduleId": module_id,
        "name": name,
        "description": description,
        "framework": framework,
        "source": {
            "sourceId": source_id,
            "provider": provider,
            "repository": repository,
            "repositoryUrl": repository_url,
            "releaseUrl": repository_url,
        },
        "latestRelease": {
            "tag": version,
            "version": version,
            "publishedAt": published_at,
            "assets": assets,
        },
        "requirements": {
            "minimumKernelSuVersion": None,
            "minimumKernelUapi": None,
            "requiresZygisk": False,
            "requiresMetamodule": False,
            "supportedAndroidApi": [],
            "supportedAbis": [],
        },
        "inspection": {
            "modulePropParsed": False,
            "installScripts": [],
            "systemOverlayPaths": [],
            "sepolicyChanges": False,
            "riskFlags": ["not_yet_inspected"],
        },
        "provenance": {
            "discoveredAt": discovered_at or _now_iso(),
            "attribution": f"Upstream project: {repository or module_id}",
        },
    }


def parse_magisk_alt_repo(
    payload: dict[str, Any],
    *,
    source_name: str = "magisk-alt-repo",
    discovered_at: str | None = None,
) -> list[dict[str, Any]]:
    """Parse Magisk Alt Repo JSON v1 or v2 into unified ModuleRecord objects."""
    if not isinstance(payload, dict) or not isinstance(payload.get("modules"), list):
        raise ModuleRepoError("expected object with a 'modules' list")

    records: list[dict[str, Any]] = []
    for item in payload["modules"]:
        if not isinstance(item, dict):
            continue
        module_id = item.get("id")
        if not isinstance(module_id, str) or not module_id.strip():
            continue

        # v2 wraps display metadata in "meta" or provides camelCase zipUrl; v1 uses flat fields.
        meta = item.get("meta") if isinstance(item.get("meta"), dict) else {}
        name = item.get("name") or meta.get("name") or module_id
        description = item.get("description") or meta.get("description")
        repo_url = item.get("repo") or item.get("homepage") or meta.get("url")
        repository = None
        if isinstance(repo_url, str) and "github.com/" in repo_url:
            repository = repo_url.split("github.com/", 1)[1].strip("/").removesuffix(".git")

        zip_url = item.get("zipUrl") or item.get("zip_url")
        version = item.get("version") or meta.get("version")
        checksum = item.get("checksum") or item.get("sha256")
        if isinstance(checksum, str) and len(checksum) != 64:
            checksum = None

        records.append(_build_record(
            module_id=module_id.strip(),
            name=str(name),
            description=str(description) if description else None,
            framework=["magisk"],
            provider="magisk_repo",
            source_id=f"{source_name}:{module_id.strip()}",
            repository=repository,
            repository_url=repo_url if isinstance(repo_url, str) else None,
            version=str(version) if version is not None else None,
            zip_url=zip_url if isinstance(zip_url, str) else None,
            sha256=checksum.lower() if isinstance(checksum, str) else None,
            published_at=item.get("last_update") if isinstance(item.get("last_update"), str) else None,
            discovered_at=discovered_at,
        ))
    return records


def normalize_framework_module(
    item: dict[str, Any],
    *,
    framework: str,
    provider: str,
    discovered_at: str | None = None,
) -> dict[str, Any]:
    """Normalize a KernelSU or APatch module index entry into a ModuleRecord."""
    if framework not in {"kernelsu", "apatch", "magisk"}:
        raise ModuleRepoError(f"unsupported framework: {framework}")
    module_id = item.get("moduleId") or item.get("id")
    if not isinstance(module_id, str) or not module_id.strip():
        raise ModuleRepoError("module entry is missing 'id'/'moduleId'")
    module_id = module_id.strip()
    repository = item.get("repository")
    repository_url = item.get("repositoryUrl") or (
        f"https://github.com/{repository}" if isinstance(repository, str) else None
    )
    frameworks = item.get("framework")
    if not isinstance(frameworks, list) or not frameworks:
        frameworks = [framework]
    return _build_record(
        module_id=module_id,
        name=str(item.get("name") or module_id),
        description=str(item["description"]) if item.get("description") else None,
        framework=frameworks,
        provider=provider,
        source_id=f"{provider}:{repository or module_id}",
        repository=repository if isinstance(repository, str) else None,
        repository_url=repository_url if isinstance(repository_url, str) else None,
        version=str(item["version"]) if item.get("version") is not None else None,
        zip_url=item.get("zipUrl") or item.get("zip_url"),
        sha256=item.get("sha256"),
        size=item.get("size") if isinstance(item.get("size"), int) else None,
        published_at=item.get("publishedAt") if isinstance(item.get("publishedAt"), str) else None,
        discovered_at=discovered_at,
    )


def dedupe_modules(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Deduplicate modules by moduleId, surfacing source conflicts instead of overwriting."""
    by_id: dict[str, dict[str, Any]] = {}
    conflicts: list[dict[str, Any]] = []

    for rec in records:
        mid = rec["moduleId"]
        existing = by_id.get(mid)
        if existing is None:
            by_id[mid] = rec
            continue

        existing_repo = existing["source"].get("repositoryUrl")
        incoming_repo = rec["source"].get("repositoryUrl")
        if existing_repo and incoming_repo and existing_repo != incoming_repo:
            conflicts.append({
                "moduleId": mid,
                "reason": "different_repository_url",
                "kept": existing_repo,
                "conflicting": incoming_repo,
            })
            flags = existing["inspection"].setdefault("riskFlags", [])
            if "source_conflict" not in flags:
                flags.append("source_conflict")
            continue

        merged_fw = sorted(set(existing.get("framework", [])) | set(rec.get("framework", [])))
        existing["framework"] = merged_fw

    return list(by_id.values()), conflicts
