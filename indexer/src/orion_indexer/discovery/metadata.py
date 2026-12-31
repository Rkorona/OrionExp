"""Fill record['apk'] for records whose APK has not been parsed yet."""
from __future__ import annotations

import logging
from typing import Callable

from ..parsers.apk import ApkError, read_apk

log = logging.getLogger(__name__)


def _preferred_asset(record: dict) -> dict | None:
    apks = [a for a in record["latestRelease"]["assets"] if a["format"] == "apk"]
    rank = lambda a: (0 if "arm64-v8a" in a["abis"] else 1 if not a["abis"] or "universal" in a["abis"] else 2, a["size"])
    return min(apks, key=rank, default=None)


def add_apk_metadata(records: list[dict], *, limit: int, reader: Callable[[str, int], dict] = read_apk) -> tuple[int, int]:
    """Parse at most `limit` new APKs. Returns (parsed, failed).

    Unparsable files are remembered per asset id; transport errors are retried next run.
    """
    parsed = failed = attempts = 0
    for record in records:
        asset = _preferred_asset(record)
        if asset is None or record.get("apk", {}).get("assetId") == asset["id"]:
            continue
        if attempts >= limit:
            break
        attempts += 1
        try:
            record["apk"] = {"assetId": asset["id"], **reader(asset["url"], asset["size"])}
        except ApkError as exc:
            record["apk"] = {"assetId": asset["id"], "error": str(exc)[:200]}
            failed += 1
            log.warning("%s: %s", record["source"]["repository"], exc)
        except OSError as exc:
            failed += 1
            log.warning("%s: %s", record["source"]["repository"], exc)
        else:
            record["verification"]["packageMetadataParsed"] = True
            parsed += 1
    return parsed, failed
