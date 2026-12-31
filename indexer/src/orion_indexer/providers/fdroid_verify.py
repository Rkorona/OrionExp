"""Download an F-Droid index and check it against the repository's signed entry.jar."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
import urllib.request
import zipfile
from pathlib import Path

# SHA-256 of each repository's signing certificate, as published by the repository.
FINGERPRINTS = {
    "fdroid": "43238D512C1E5EB2D6569F4A3AFBF5523418B82E0A3ED1552770ABB9A9C9CCAB",
    "izzy": "3BF0D6ABFEAE2F401707B6D966BE743BF0EEE49C2561B9BA39073711F628937A",
}


class VerifyError(ValueError):
    pass


def _run(*command: str) -> str:
    result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    if result.returncode:
        raise VerifyError(f"{command[0]} failed: {result.stdout.strip()[-200:]}")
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


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "orion-indexer/0.1"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def fetch_index(name: str, base: str) -> dict:
    """Retry once, because the repository may be updated between the two downloads."""
    for attempt in (1, 2):
        with tempfile.TemporaryDirectory() as directory:
            jar = Path(directory) / "entry.jar"
            jar.write_bytes(_download(base + "/entry.jar"))
            entry = signed_entry(jar, FINGERPRINTS[name])
        data = _download(base + entry["index"]["name"])
        if hashlib.sha256(data).hexdigest() == entry["index"]["sha256"]:
            return json.loads(data)
    raise VerifyError(f"{name}: index does not match the signed hash")
