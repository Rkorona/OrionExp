import unittest

from orion_indexer.publisher.module_store import merge


def entry(module_id):
    return {"id": module_id, "name": module_id, "version": "1", "versionCode": 3, "author": "a",
            "description": "", "repository": "a/b", "stars": 1, "publishedAt": "2026-01-01T00:00:00Z",
            "asset": {"url": "https://github.com/a/b/x.zip", "size": 5}}


class ModuleStoreTests(unittest.TestCase):
    def test_upstream_wins_and_new_modules_are_unverified(self):
        upstream = {"name": "repo", "modules": [{"id": "Foo_Bar", "verified": True}]}
        merged = merge(upstream, [entry("foo-bar"), entry("new")])
        self.assertEqual(merged["name"], "repo")
        self.assertEqual([m["id"] for m in merged["modules"]], ["Foo_Bar", "new"])
        self.assertTrue(merged["modules"][0]["verified"])
        self.assertFalse(merged["modules"][1]["verified"])
        self.assertEqual(merged["modules"][1]["versions"][0]["versionCode"], 3)
