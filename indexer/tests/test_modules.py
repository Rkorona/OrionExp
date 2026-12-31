from __future__ import annotations

import io
import unittest
import zipfile

from orion_indexer.parsers.module_zip import (
    ModuleZipError,
    check_compatibility,
    inspect_module_zip,
    parse_module_prop,
)
from orion_indexer.providers.module_repos import (
    ModuleRepoError,
    dedupe_modules,
    normalize_framework_module,
    parse_magisk_alt_repo,
)


def _make_zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


class ModuleZipTests(unittest.TestCase):
    def test_parse_module_prop_skips_comments_and_missing_values(self):
        props = parse_module_prop(
            """
            # comment
            id=example_mod
            name = Example Mod
            version=v1.2.3
            badline
            """
        )
        self.assertEqual(props, {"id": "example_mod", "name": "Example Mod", "version": "v1.2.3"})
        self.assertNotIn("minApi", props)

    def test_inspect_module_zip_flags_risks_and_scope(self):
        data = _make_zip({
            "module.prop": b"id=demo\nname=Demo\nminApi=30\nminKernelSu=11000\n",
            "customize.sh": b"echo install\n",
            "service.sh": b"echo boot\n",
            "sepolicy.rule": b"allow a b c\n",
            "system/bin/tool": b"\x7fELFdummy",
            "zygisk/arm64-v8a.so": b"\x7fELFdummy",
        })
        info = inspect_module_zip(data)
        self.assertTrue(info["modulePropParsed"])
        self.assertTrue(info["sepolicyChanges"])
        self.assertTrue(info["requiresZygisk"])
        self.assertEqual(info["supportedAbis"], ["arm64-v8a"])
        self.assertEqual(info["installScripts"], ["customize.sh", "service.sh"])
        self.assertEqual(info["systemOverlayPaths"], ["system/bin/tool"])
        self.assertTrue(
            {"system_overlay", "sepolicy_changes", "boot_scripts", "native_binaries"}
            <= set(info["riskFlags"])
        )
        self.assertEqual(len(info["sha256"]), 64)

        plan = check_compatibility(
            info,
            device_abi="arm64-v8a",
            android_api=37,
            kernelsu_version=32687,
            has_zygisk=True,
        )
        self.assertTrue(plan["compatible"])
        self.assertTrue(plan["requiresUserConfirmation"])
        self.assertTrue(plan["changeScope"]["sepolicyChanges"])

        incompatible = check_compatibility(
            info,
            device_abi="x86_64",
            android_api=28,
            kernelsu_version=1000,
            has_zygisk=False,
        )
        self.assertFalse(incompatible["compatible"])
        self.assertEqual(len(incompatible["issues"]), 4)

    def test_inspect_module_zip_detects_path_traversal_and_bad_zip(self):
        bad_path = _make_zip({"../evil.sh": b"rm -rf /"})
        info = inspect_module_zip(bad_path)
        self.assertIn("unsafe_zip_path", info["riskFlags"])
        self.assertIn("missing_module_prop", info["riskFlags"])
        self.assertFalse(check_compatibility(info)["compatible"])

        with self.assertRaises(ModuleZipError):
            inspect_module_zip(b"not a zip")


class ModuleRepoTests(unittest.TestCase):
    def test_parse_magisk_alt_repo_v1_and_v2(self):
        v1 = {
            "modules": [
                {
                    "id": "mod_v1",
                    "name": "Mod V1",
                    "version": "1.0",
                    "zip_url": "https://example.com/mod-v1.zip",
                    "repo": "https://github.com/org/mod-v1",
                }
            ]
        }
        v2 = {
            "modules": [
                {
                    "id": "mod_v2",
                    "version": "2.1",
                    "zipUrl": "https://example.com/mod-v2.zip",
                    "checksum": "a" * 64,
                    "meta": {"name": "Mod V2", "description": "desc", "url": "https://github.com/org/mod-v2"},
                }
            ]
        }
        r1 = parse_magisk_alt_repo(v1, discovered_at="2026-12-31T00:00:00Z")
        r2 = parse_magisk_alt_repo(v2, discovered_at="2026-12-31T00:00:00Z")
        self.assertEqual(r1[0]["moduleId"], "mod_v1")
        self.assertEqual(r1[0]["source"]["repository"], "org/mod-v1")
        self.assertEqual(r2[0]["name"], "Mod V2")
        self.assertEqual(r2[0]["latestRelease"]["assets"][0]["sha256"], "a" * 64)

        with self.assertRaises(ModuleRepoError):
            parse_magisk_alt_repo({})

    def test_normalize_and_dedupe_surfaces_conflicts(self):
        ksu = normalize_framework_module(
            {"id": "shared_mod", "name": "Shared", "repository": "alice/shared_mod", "version": "1.0"},
            framework="kernelsu",
            provider="kernelsu_repo",
            discovered_at="2026-12-31T00:00:00Z",
        )
        apatch_same = normalize_framework_module(
            {"id": "shared_mod", "name": "Shared", "repository": "alice/shared_mod", "version": "1.0"},
            framework="apatch",
            provider="apatch_repo",
            discovered_at="2026-12-31T00:00:00Z",
        )
        apatch_conflict = normalize_framework_module(
            {"id": "shared_mod", "name": "Forked", "repository": "bob/shared_mod", "version": "9.0"},
            framework="apatch",
            provider="apatch_repo",
            discovered_at="2026-12-31T00:00:00Z",
        )

        merged, conflicts = dedupe_modules([ksu, apatch_same, apatch_conflict])
        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["framework"], ["apatch", "kernelsu"])
        self.assertIn("source_conflict", merged[0]["inspection"]["riskFlags"])
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["conflicting"], "https://github.com/bob/shared_mod")
