"""Download an F-Droid index and check it against the repository's signed entry.jar."""
from __future__ import annotations

import hashlib
import json
import posixpath
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

from .. import http

MAX_INDEX_BYTES = 128 * 1024 * 1024
MAX_JAR_BYTES = 4 * 1024 * 1024

# SHA-256 of each repository's signing certificate, as published by the repository.
# Update these pinned fingerprints only after verifying an official key rotation announcement.
FINGERPRINTS = {
    "fdroid": "43238D512C1E5EB2D6569F4A3AFBF5523418B82E0A3ED1552770ABB9A9C9CCAB",
    "izzy": "3BF0D6ABFEAE2F401707B6D966BE743BF0EEE49C2561B9BA39073711F628937A",
}


class VerifyError(ValueError):
    pass


def _run(*command: str) -> str:
    result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()[-200:]
        raise VerifyError(f"{command[0]} failed: {detail}")
    return result.stdout


def signed_entry(jar: Path, fingerprint: str) -> dict:
    """Return entry.json only if it is signed by exactly the pinned certificate."""
    with zipfile.ZipFile(jar) as archive:
        if archive.namelist().count("entry.json") != 1:
            raise VerifyError("entry.jar must contain exactly one entry.json")
        content = archive.read("entry.json")
    # jarsigner exits 0 for unsigned jars, so require the "signed" flag on the entry itself.
    listing = _run("jarsigner", "-J-Duser.language=en", "-verify", "-verbose", str(jar))
    if "jar verified." not in listing or not re.search(r"(?m)^\s*s[m ]?[k ]?.*\sentry\.json$", listing):
        raise VerifyError("entry.json is not covered by a valid signature")
    certs = _run("keytool", "-J-Duser.language=en", "-printcert", "-jarfile", str(jar))
    found = {m.replace(":", "").upper() for m in re.findall(r"SHA256:\s*([0-9A-Fa-f:]{95})", certs)}
    if found != {fingerprint}:
        raise VerifyError("entry.jar is not signed with the pinned certificate")
    return json.loads(content)


def _safe_index_path(name: object) -> str:
    if not isinstance(name, str) or not name or "\\" in name or "://" in name or name.startswith("//"):
        raise VerifyError(f"invalid index path: {name!r}")
    normalized = posixpath.normpath(name.lstrip("/"))
    if normalized in ("", ".") or normalized == ".." or normalized.startswith("../"):
        raise VerifyError(f"unsafe index path: {name!r}")
    return "/" + normalized


def _download(url: str, *, max_bytes: int = MAX_INDEX_BYTES) -> bytes:
    return http.fetch_bytes(url, timeout=120.0, max_bytes=max_bytes)


def fetch_index(name: str, base: str) -> dict:
    """Retry once, because the repository may be updated between the two downloads."""
    if name not in FINGERPRINTS:
        raise VerifyError(f"unknown repository: {name}")
    for attempt in (1, 2):
        with tempfile.TemporaryDirectory() as directory:
            jar = Path(directory) / "entry.jar"
            jar.write_bytes(_download(base + "/entry.jar", max_bytes=MAX_JAR_BYTES))
            entry = signed_entry(jar, FINGERPRINTS[name])
        index_path = _safe_index_path(entry["index"]["name"])
        data = _download(base.rstrip("/") + index_path, max_bytes=MAX_INDEX_BYTES)
        if hashlib.sha256(data).hexdigest() == entry["index"]["sha256"]:
            return json.loads(data)
    raise VerifyError(f"{name}: index does not match the signed hash")
