"""Load and strictly validate discovery query files."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Query:
    id: str
    expression: str
    enabled: bool = True
    max_results: int = 100
    pushed_within_days: int | None = None
    sort: str = "updated"


_ALLOWED = {"id", "expression", "enabled", "max_results", "pushed_within_days", "sort"}


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def load_queries(path: Path) -> list[Query]:
    files = sorted(path.glob("*.yml")) if path.is_dir() else [path]
    if not files:
        raise ConfigError(f"no query files in {path}")
    queries: list[Query] = []
    seen: set[str] = set()
    for file in files:
        try:
            data = yaml.safe_load(file.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            raise ConfigError(f"{file}: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("queries"), list):
            raise ConfigError(f"{file}: expected a top-level 'queries' list")
        for raw in data["queries"]:
            if not isinstance(raw, dict) or set(raw) - _ALLOWED:
                raise ConfigError(f"{file}: invalid query entry or unknown key: {raw!r}")
            query_id, expression = raw.get("id"), raw.get("expression")
            if not isinstance(query_id, str) or not query_id.strip():
                raise ConfigError(f"{file}: query 'id' must be a non-empty string")
            if not isinstance(expression, str) or not 0 < len(expression.strip()) <= 200:
                raise ConfigError(f"{file}: {query_id}: 'expression' must be 1..200 characters")
            if query_id in seen:
                raise ConfigError(f"{file}: duplicate query id {query_id}")
            query = Query(**raw)
            if not isinstance(query.enabled, bool):
                raise ConfigError(f"{file}: {query_id}: 'enabled' must be true or false")
            if not _is_int(query.max_results) or not 1 <= query.max_results <= 1000:
                raise ConfigError(f"{file}: {query_id}: 'max_results' must be 1..1000")
            days = query.pushed_within_days
            if days is not None and (not _is_int(days) or not 1 <= days <= 3650):
                raise ConfigError(f"{file}: {query_id}: 'pushed_within_days' must be 1..3650")
            if query.sort not in {"updated", "stars"}:
                raise ConfigError(f"{file}: {query_id}: 'sort' must be 'updated' or 'stars'")
            seen.add(query_id)
            queries.append(query)
    return queries
