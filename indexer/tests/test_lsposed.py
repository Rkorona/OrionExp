import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from orion_indexer.providers.lsposed import enrich_items, extract_upstream_repo, to_items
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

    def test_extract_upstream_repo_from_readme(self):
        readme = (
            "# 背屏控制\n"
            "源码继续维护在 [RongShangs/bright](https://github.com/RongShangs/bright)，本仓库仅用于模块介绍与发布。\n"
            "感谢 [SomeLib](https://github.com/foo/bar) 提供依赖。\n"
            "参考 [LSPosed](https://github.com/LSPosed/LSPosed)\n"
            "[官网](https://bright.rongshangs.top/) · [源码与问题反馈](https://github.com/RongShangs/bright)\n"
            "[完整使用说明](https://github.com/RongShangs/bright/blob/master/README.md)\n"
        )
        self.assertEqual(
            extract_upstream_repo(readme, "top.rongshangs.brightnesslock"),
            "https://github.com/RongShangs/bright",
        )
        # Ignores mirror/blacklisted owners only.
        self.assertEqual(
            extract_upstream_repo(
                "See https://github.com/Xposed-Modules-Repo/a.b and https://github.com/LSPosed/LSPosed",
                "a.b",
            ),
            "",
        )

    def test_enrich_items_resolves_upstream_and_uses_cache(self):
        entry = {
            "id": "oe-lsp-top.rongshangs.brightnesslock",
            "packageName": "top.rongshangs.brightnesslock",
            "repoUrl": "https://github.com/Xposed-Modules-Repo/top.rongshangs.brightnesslock",
            "sourceCode": "",
            "githubRepo": "",
            "icon": "",
        }
        calls = {"readme": 0, "media": 0}

        def fake_fetch(url):
            calls["readme"] += 1
            return "源码维护在 [RongShangs/bright](https://github.com/RongShangs/bright)"

        def fake_media(slug):
            calls["media"] += 1
            if slug == "RongShangs/bright":
                return {"icon": "https://raw.githubusercontent.com/RongShangs/bright/HEAD/icon.png",
                        "screenshots": ["https://raw.githubusercontent.com/RongShangs/bright/HEAD/s1.png"]}
            return {"icon": "", "screenshots": []}

        with tempfile.TemporaryDirectory() as tmp:
            cache_path = Path(tmp) / "lsposed-cache.json"
            resolved, icons = enrich_items(
                [entry], cache_path=cache_path, fetch_text=fake_fetch, media_fetcher=fake_media, now=NOW
            )
            self.assertEqual((resolved, icons), (1, 1))
            self.assertEqual(entry["sourceCode"], "https://github.com/RongShangs/bright")
            self.assertEqual(entry["repoUrl"], "https://github.com/RongShangs/bright")
            self.assertEqual(entry["githubRepo"], "")
            self.assertTrue(entry["icon"].endswith("/icon.png"))
            self.assertEqual(len(entry["screenshots"]), 1)

            # Second run with fresh entry hits cache and makes zero fetches.
            entry2 = {**entry, "sourceCode": "", "icon": "", "screenshots": [],
                      "repoUrl": "https://github.com/Xposed-Modules-Repo/top.rongshangs.brightnesslock"}
            resolved2, icons2 = enrich_items(
                [entry2], cache_path=cache_path, fetch_text=fake_fetch, media_fetcher=fake_media, now=NOW
            )
            self.assertEqual((resolved2, icons2), (1, 1))
            self.assertEqual(calls, {"readme": 1, "media": 1})
            self.assertEqual(entry2["repoUrl"], "https://github.com/RongShangs/bright")


if __name__ == "__main__":
    unittest.main()
