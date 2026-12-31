import unittest
from datetime import datetime, timezone

from orion_indexer.providers.fdroid import to_items
from orion_indexer.publisher.orion import append_fdroid

NOW = datetime(2027, 1, 1, tzinfo=timezone.utc)
ADDED = int(datetime(2026, 12, 1, tzinfo=timezone.utc).timestamp() * 1000)


def version(code, name, abis=(), added=ADDED, **extra):
    return {"added": added, "file": {"name": f"/a_{code}.apk", "size": 1048576},
            "manifest": {"versionCode": code, "versionName": name, "nativecode": list(abis)}, **extra}


def index(*versions):
    return {"packages": {"org.a": {
        "metadata": {"name": {"en-US": "A"}, "sourceCode": "https://github.com/o/a"},
        "versions": {str(i): v for i, v in enumerate(versions)}}}}


class FdroidTest(unittest.TestCase):
    def test_picks_newest_stable_arm64(self):
        item = to_items(index(version(1, "1.0"), version(3, "2.0", ["arm64-v8a"]),
                              version(2, "2.0", ["armeabi-v7a"]),
                              version(9, "3.0-beta", releaseChannels=["Beta"])), "fdroid", now=NOW)[0]
        self.assertEqual(item["version"], "2.0")
        self.assertEqual([v["arch"] for v in item["variants"]], ["ARMv8a", "ARMv7a"])
        self.assertEqual(item["downloadUrl"], "https://f-droid.org/repo/a_3.apk")
        self.assertEqual(item["githubRepo"], "")

    def test_skips_stale(self):
        self.assertEqual(to_items(index(version(1, "1.0", added=0)), "izzy", now=NOW), [])

    def test_dedupes_by_source_repository(self):
        merged = [{"id": "x", "githubRepo": "O/A"}]
        self.assertEqual(append_fdroid(merged, to_items(index(version(1, "1")), "izzy", now=NOW)), 0)


if __name__ == "__main__":
    unittest.main()
