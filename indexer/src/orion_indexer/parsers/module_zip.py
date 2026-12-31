"""Read-only inspector for KernelSU / Magisk / APatch module ZIP archives.

Never executes scripts and never extracts files to disk.
"""
from __future__ import annotations

import hashlib
import io
import posixpath
import zipfile
from typing import Any

MAX_ZIP_ENTRIES = 2000
MAX_PROP_BYTES = 64 * 1024
ELF_MAGIC = b"\x7fELF"

INSTALL_SCRIPTS = {
    "customize.sh",
    "post-fs-data.sh",
    "service.sh",
    "boot-completed.sh",
    "action.sh",
    "uninstall.sh",
    "META-INF/com/google/android/update-binary",
}
BOOT_SCRIPTS = {"post-fs-data.sh", "service.sh", "boot-completed.sh"}


class ModuleZipError(Exception):
    """The ZIP archive is invalid or cannot be inspected safely."""


def _is_unsafe_path(name: str) -> bool:
    if name.startswith("/") or name.startswith("\\") or "\\" in name:
        return True
    normalized = posixpath.normpath(name)
    return normalized == ".." or normalized.startswith("../")


def parse_module_prop(text: str) -> dict[str, str]:
    """Parse key=value lines from module.prop without inventing missing fields."""
    props: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key:
            props[key] = value.strip()
    return props


def _parse_int(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def inspect_module_zip(source: io.IOBase | bytes) -> dict[str, Any]:
    """Inspect a module ZIP in memory and return parsed metadata, scope, and risk flags."""
    buf = io.BytesIO(source) if isinstance(source, (bytes, bytearray)) else source
    sha256: str | None = None
    if isinstance(source, (bytes, bytearray)):
        sha256 = hashlib.sha256(source).hexdigest()

    try:
        zf = zipfile.ZipFile(buf, "r")
    except zipfile.BadZipFile as exc:
        raise ModuleZipError(f"invalid zip archive: {exc}") from exc

    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise ModuleZipError(f"too many entries ({len(infos)} > {MAX_ZIP_ENTRIES})")

        install_scripts: list[str] = []
        system_overlay_paths: list[str] = []
        sepolicy_changes = False
        requires_zygisk = False
        early_boot_inject = False
        has_native_binaries = False
        unsafe_paths: list[str] = []
        prop_bytes: bytes | None = None
        detected_abis: set[str] = set()

        for info in infos:
            name = info.filename
            if _is_unsafe_path(name):
                unsafe_paths.append(name)
                continue
            if info.is_dir():
                continue

            if name == "module.prop":
                if info.file_size <= MAX_PROP_BYTES:
                    prop_bytes = zf.read(info)
            if name in INSTALL_SCRIPTS:
                install_scripts.append(name)
            if name.startswith("system/"):
                system_overlay_paths.append(name)
            if name == "sepolicy.rule" or name.endswith("/sepolicy.rule"):
                sepolicy_changes = True
            if name.startswith("zygisk/"):
                requires_zygisk = True
                parts = name.split("/")
                if len(parts) >= 2 and parts[1] in {"arm64-v8a.so", "armeabi-v7a.so", "x86_64.so", "x86.so"}:
                    detected_abis.add(parts[1][:-3])
            if name.startswith("initrc/") or name.startswith("preinit/"):
                early_boot_inject = True
            if name.endswith(".so") or name.startswith("bin/"):
                try:
                    with zf.open(info, "r") as member:
                        if member.read(4) == ELF_MAGIC:
                            has_native_binaries = True
                except (zipfile.BadZipFile, RuntimeError):
                    pass

    props = parse_module_prop(prop_bytes.decode("utf-8", errors="replace")) if prop_bytes is not None else {}
    module_prop_parsed = bool(props.get("id"))

    risk_flags: list[str] = []
    if unsafe_paths:
        risk_flags.append("unsafe_zip_path")
    if not module_prop_parsed:
        risk_flags.append("missing_module_prop")
    if system_overlay_paths:
        risk_flags.append("system_overlay")
    if sepolicy_changes:
        risk_flags.append("sepolicy_changes")
    if any(s in BOOT_SCRIPTS for s in install_scripts):
        risk_flags.append("boot_scripts")
    if early_boot_inject:
        risk_flags.append("early_boot_inject")
    if has_native_binaries:
        risk_flags.append("native_binaries")

    return {
        "modulePropParsed": module_prop_parsed,
        "moduleProp": props,
        "installScripts": sorted(install_scripts),
        "systemOverlayPaths": sorted(system_overlay_paths),
        "sepolicyChanges": sepolicy_changes,
        "requiresZygisk": requires_zygisk,
        "supportedAbis": sorted(detected_abis),
        "riskFlags": risk_flags,
        "unsafePaths": sorted(unsafe_paths),
        "sha256": sha256,
        "requirements": {
            "minimumMagiskVersion": _parse_int(props.get("minMagisk") or props.get("minMagiskVersion")),
            "minimumKernelSuVersion": _parse_int(props.get("minKernelSu") or props.get("minKsuVersion")),
            "minimumAndroidApi": _parse_int(props.get("minApi")),
            "requiresZygisk": requires_zygisk,
        },
    }


def check_compatibility(
    inspection: dict[str, Any],
    *,
    device_abi: str | None = None,
    android_api: int | None = None,
    kernelsu_version: int | None = None,
    has_zygisk: bool | None = None,
) -> dict[str, Any]:
    """Compare declared module requirements against a device profile.

    Never assumes compatibility when a requirement or device field is unknown.
    """
    issues: list[str] = []
    warnings: list[str] = []

    if "unsafe_zip_path" in inspection.get("riskFlags", []):
        issues.append("ZIP contains unsafe path traversal entries")
    if not inspection.get("modulePropParsed"):
        issues.append("missing or invalid module.prop")

    abis = inspection.get("supportedAbis") or []
    if abis and device_abi and device_abi not in abis:
        issues.append(f"ABI mismatch: module has {abis}, device is {device_abi}")

    reqs = inspection.get("requirements") or {}
    min_api = reqs.get("minimumAndroidApi")
    if min_api is not None and android_api is not None and android_api < min_api:
        issues.append(f"Android API {android_api} is below required {min_api}")

    min_ksu = reqs.get("minimumKernelSuVersion")
    if min_ksu is not None and kernelsu_version is not None and kernelsu_version < min_ksu:
        issues.append(f"KernelSU {kernelsu_version} is below required {min_ksu}")

    if reqs.get("requiresZygisk"):
        if has_zygisk is False:
            issues.append("requires Zygisk, which is not enabled")
        elif has_zygisk is None:
            warnings.append("requires Zygisk (status unknown)")

    if not reqs.get("minimumKernelSuVersion") and not reqs.get("minimumMagiskVersion"):
        warnings.append("minimum root manager version not declared")

    return {
        "compatible": len(issues) == 0,
        "issues": issues,
        "warnings": warnings,
        "changeScope": {
            "systemOverlayCount": len(inspection.get("systemOverlayPaths") or []),
            "installScripts": inspection.get("installScripts") or [],
            "sepolicyChanges": bool(inspection.get("sepolicyChanges")),
        },
        "requiresUserConfirmation": True,
    }
