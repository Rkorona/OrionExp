"""Merge our modules into the Magisk Alt Repo v2 JSON that Orion's module page reads."""
from __future__ import annotations

import argparse
import json
import logging
import re
import urllib.request
from datetime import datetime
from pathlib import Path

from .catalog import write_json

log = logging.getLogger("orion_module_store")

UPSTREAM = "https://raw.githubusercontent.com/Magisk-Modules-Alt-Repo/json-v2/main/json/modules.json"


def _key(module_id: str) -> str:
    """Same id normalisation Orion uses when it merges repositories."""
    return re.sub(r"[^a-z0-9]", "", module_id.lower())


def to_v2(entry: dict) -> dict:
    timestamp = datetime.fromisoformat(entry["publishedAt"].replace("Z", "+00:00")).timestamp()
    code = entry.get("versionCode", 0)
    return {
        "id": entry["id"],
        "name": entry["name"],
        "version": entry["version"],
        "versionCode": code,
        "author": entry["author"],
        "description": entry["description"],
        "verified": False,
        "timestamp": timestamp,
        "size": entry["asset"]["size"],
        "stars": entry["stars"],
        "track": {"type": "GIT", "source": f"https://github.com/{entry['repository']}"},
        "versions": [{"timestamp": timestamp, "version": entry["version"], "versionCode": code,
                      "zipUrl": entry["asset"]["url"], "changelog": ""}],
    }


def merge(upstream: dict, ours: list[dict]) -> dict:
    """Upstream entries stay untouched and win on id clashes."""
    modules = list(upstream["modules"])
    seen = {_key(m["id"]) for m in modules}
    for entry in ours:
        if _key(entry["id"]) not in seen:
            seen.add(_key(entry["id"]))
            modules.append(to_v2(entry))
    return {**upstream, "modules": modules}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the module list for Orion")
    parser.add_argument("--modules", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        with urllib.request.urlopen(UPSTREAM, timeout=60) as response:
            upstream = json.load(response)
        if not upstream.get("modules"):
            raise ValueError("upstream has no modules")
        ours = json.loads(args.modules.read_text(encoding="utf-8"))["modules"]
        merged = merge(upstream, ours)
    except (OSError, ValueError, KeyError) as exc:
        # Keep the previously published file rather than publishing a partial list.
        log.error("%s; nothing written", exc)
        return 2
    write_json(merged, args.output)
    log.info("modules=%d added=%d", len(merged["modules"]), len(merged["modules"]) - len(upstream["modules"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
