"""Validate, assemble and atomically write the catalog."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from importlib import resources
from pathlib import Path

from jsonschema import Draft202012Validator

_SCHEMA = json.loads(resources.files("orion_indexer").joinpath("app-record.schema.json").read_text("utf-8"))
_VALIDATOR = Draft202012Validator(_SCHEMA)


class CatalogError(Exception):
    pass


def record_errors(record: dict) -> list[str]:
    return [f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}" for e in _VALIDATOR.iter_errors(record)]


def content_digest(sources: list, apps: list, modules: list) -> str:
    """SHA-256 of the canonical JSON of the catalog content (keys sorted, no spaces)."""
    payload = json.dumps(
        {"sources": sources, "apps": apps, "modules": modules},
        sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_catalog(path: Path) -> dict | None:
    """Return the previous catalog, None if absent. Corruption is an error, not 'empty'."""
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["schemaVersion"] != 1:
            raise CatalogError(f"{path}: unsupported schemaVersion")
        if content_digest(data["sources"], data["apps"], data["modules"]) != data["manifest"]["sha256"]:
            raise CatalogError(f"{path}: checksum mismatch")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise CatalogError(f"{path}: unreadable catalog: {exc}") from exc
    return data


def load_scan_state(path: Path) -> dict[str, str]:
    """Scheduling hints only, so a missing or damaged file just means 'start over'."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, str)}


def build_catalog(apps: list[dict], sources: list[dict], *, now: str) -> dict:
    apps = sorted(apps, key=lambda a: a["id"])
    return {
        "schemaVersion": 1,
        "catalogVersion": now.replace("-", "").replace(":", ""),
        "generatedAt": now,
        "sources": sources,
        "apps": apps,
        "modules": [],
        "manifest": {"appCount": len(apps), "moduleCount": 0, "sha256": content_digest(sources, apps, [])},
    }


def write_json(data: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
