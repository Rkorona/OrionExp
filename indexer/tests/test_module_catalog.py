import hashlib
import io
import unittest
import zipfile
from datetime import datetime, timezone

from orion_indexer.discovery.modules import allowed, build_entry, good_enough, pick_asset, registry, run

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

    def test_filters_stale(self):
        now = datetime(2027, 1, 1, tzinfo=timezone.utc)
        entry = {"id": "a", "name": "Demo", "publishedAt": "2026-01-01T00:00:00Z"}
        self.assertTrue(allowed(entry, now))
        self.assertFalse(allowed({**entry, "publishedAt": "2020-01-01T00:00:00Z"}, now))

    def test_picks_release_zip(self):
        zips = [{"name": n, "size": 1, "browser_download_url": "https://github.com/" + n}
                for n in ("m-debug.zip", "m-release.zip")]
        self.assertEqual(pick_asset([{**RELEASE, "assets": zips}])[1]["name"], "m-release.zip")
        self.assertIsNone(pick_asset([{**RELEASE, "prerelease": True, "assets": zips}]))

    def test_registry_verifies_digest_and_id(self):
        data = archive({"module.prop": "id=demo\n"})
        summary = {"id": "demo", "stars": None, "stable": {"versionCode": 2, "publishedAt": "2026-12-01T00:00:00Z"}}
        release = {"prerelease": False, "version": "2", "versionCode": 2, "publishedAt": "2026-12-01T00:00:00Z",
                   "zip": {"url": ASSET["browser_download_url"], "size": len(data),
                           "sha256": hashlib.sha256(data).hexdigest()}}

        def get(url):
            if url.endswith("v1/modules.json"):
                return {"modules": [summary]}
            return {"source": {"fullName": "o/m"}, "releases": [release]}

        entries, ids = registry([], fetch=lambda url: data, get=get)
        self.assertEqual((entries[0]["source"], entries[0]["versionCode"], ids), ("kernelsu", 2, {"demo"}))
        release["zip"]["sha256"] = "0" * 64
        self.assertEqual(registry([], fetch=lambda url: data, get=get)[0], [])

    def test_registry_id_cannot_be_claimed_by_a_topic_repository(self):
        class Client:
            def search_repositories(self, query, **_):
                return [{**REPO, "stargazers_count": 999}]

            def list_releases(self, name):
                return [{**RELEASE, "assets": [{**ASSET, "name": "m.zip", "size": 1}]}]

        found = run(Client(), [], [], fetch=lambda url: archive({"module.prop": "id=demo\n"}),
                    get=lambda url: {"modules": [{"id": "demo", "kind": "script"}]})
        self.assertEqual(found, [])

    def test_low_star_quality_bar(self):
        now = datetime(2027, 1, 1, tzinfo=timezone.utc)
        entry = {"versionCode": 1, "description": "d", "publishedAt": "2026-12-01T00:00:00Z"}
        self.assertTrue(good_enough(entry, {"license": {"key": "mit"}}, now))
        self.assertFalse(good_enough(entry, {"license": None}, now))
        self.assertFalse(good_enough({**entry, "versionCode": 0}, {"license": {}}, now))


if __name__ == "__main__":
    unittest.main()
