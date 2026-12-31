import io
import unittest
import zipfile
from datetime import datetime, timezone

from orion_indexer.discovery.modules import allowed, build_entry, pick_asset

REPO = {"name": "m", "full_name": "o/m", "stargazers_count": 9}
RELEASE = {"tag_name": "v1", "published_at": "2026-12-01T00:00:00Z"}
ASSET = {"id": 1, "browser_download_url": "https://github.com/o/m/releases/download/v1/m.zip"}


def archive(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return out.getvalue()


class ModuleCatalogTest(unittest.TestCase):
    def test_entry_records_hash_and_risks(self):
        entry = build_entry(REPO, RELEASE, ASSET, archive({"module.prop": "id=demo\n", "service.sh": ""}))
        self.assertEqual(entry["id"], "demo")
        self.assertEqual(len(entry["asset"]["sha256"]), 64)
        self.assertIn("boot_scripts", entry["riskFlags"])

    def test_rejects_non_modules_and_traversal(self):
        for files in ({"a.txt": ""}, {"module.prop": "id=a\n", "../x": ""}):
            self.assertIsNone(build_entry(REPO, RELEASE, ASSET, archive(files)))

    def test_filters_patchers_and_stale(self):
        now = datetime(2027, 1, 1, tzinfo=timezone.utc)
        entry = {"id": "a", "name": "Demo", "publishedAt": "2026-01-01T00:00:00Z"}
        self.assertTrue(allowed(entry, now))
        self.assertFalse(allowed({**entry, "name": "YouTube ReVanced"}, now))
        self.assertFalse(allowed({**entry, "publishedAt": "2020-01-01T00:00:00Z"}, now))

    def test_picks_release_zip(self):
        zips = [{"name": n, "size": 1, "browser_download_url": "https://github.com/" + n}
                for n in ("m-debug.zip", "m-release.zip")]
        self.assertEqual(pick_asset([{**RELEASE, "assets": zips}])[1]["name"], "m-release.zip")
        self.assertIsNone(pick_asset([{**RELEASE, "prerelease": True, "assets": zips}]))


if __name__ == "__main__":
    unittest.main()
