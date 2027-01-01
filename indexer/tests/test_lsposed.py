import unittest
from datetime import datetime, timezone

from orion_indexer.providers.lsposed import to_items
from orion_indexer.publisher.orion import strip_debug_entries

NOW = datetime(2027, 1, 1, tzinfo=timezone.utc)


def release(tag, asset, date="2026-12-01T00:00:00Z", prerelease=False):
    return {"databaseId": 1, "tagName": tag, "publishedAt": date, "isPrerelease": prerelease,
            "releaseAssets": [{"name": asset, "size": 1, "downloadUrl": "https://github.com/o/r/" + asset}]}


def items(*releases, **extra):
    return to_items([{"name": "a.b", "description": "Demo", "releases": list(releases), **extra}], now=NOW)


class LsposedTest(unittest.TestCase):
    def test_prefers_stable_then_prerelease_then_debug(self):
        stable = release("1-1.0", "a.apk", "2026-06-01T00:00:00Z")
        canary = release("2-2.0", "c.apk", prerelease=True)
        debug = release("3-3.0", "a-debug.apk")
        self.assertEqual(items(debug, canary, stable)[0]["version"], "1.0")
        self.assertTrue(items(debug, canary)[0]["description"].startswith("[Pre-release]"))
        self.assertTrue(items(release("4-Canary_1", "a.apk"))[0]["description"].startswith("[Pre-release]"))
        only_debug = items(debug)
        self.assertTrue(only_debug[0]["description"].startswith("[Debug build"))
        self.assertEqual(strip_debug_entries(only_debug), [])

    def test_skips_hidden_and_stale(self):
        self.assertEqual(items(release("1-1", "a.apk"), hide=True), [])
        self.assertEqual(items(release("1-1", "a.apk", "2025-01-01T00:00:00Z")), [])

    def test_repo_url_prefers_author_repository(self):
        mirror = "https://github.com/Xposed-Modules-Repo/a.b"
        author = "https://github.com/someone/demo"
        apk = release("1-1", "a.apk")
        self.assertEqual(items(apk, url=mirror, sourceUrl=author)[0]["repoUrl"], author)
        self.assertEqual(items(apk, url=mirror, homepageUrl=author)[0]["repoUrl"], author)
        for other in ("https://example.com/demo", "https://github.com/someone"):
            self.assertEqual(items(apk, url=mirror, sourceUrl=other)[0]["repoUrl"], mirror)


if __name__ == "__main__":
    unittest.main()
