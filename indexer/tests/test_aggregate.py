import unittest

from orion_indexer.publisher.orion import merge


def record(repo_id, repo, stars):
    asset = lambda i, name, abis: {"id": f"asset:github:{i}", "name": name, "abis": abis,
                                   "url": f"https://github.com/{repo}/{name}", "size": 1048576}
    return {
        "id": f"app:github:{repo_id}", "name": "n", "stars": stars,
        "source": {"repository": repo, "repositoryUrl": f"https://github.com/{repo}"},
        "latestRelease": {"version": "1.0", "publishedAt": "2026-01-01T00:00:00Z",
                          "assets": [asset(1, "a-x86.apk", ["x86"]), asset(2, "a-arm64.apk", ["arm64-v8a"])]},
    }


class MergeTest(unittest.TestCase):
    def test_merge(self):
        official = [{"id": "x", "repoUrl": "https://github.com/Own/App"}]
        apps, stats = merge(official, [record(1, "own/app", 99), record(2, "o/low", 1), record(3, "o/new", 9)], min_stars=5)
        self.assertEqual(stats, {"official": 1, "added": 1, "duplicate": 1, "low_stars": 1})
        self.assertIs(apps[0], official[0])
        item = apps[1]
        self.assertEqual((item["id"], item["githubRepo"], item["size"]), ("oe-gh-3", "o/new", "1.0 MB"))
        self.assertEqual([v["arch"] for v in item["variants"]], ["ARMv8a", "x86"])
        self.assertTrue(item["downloadUrl"].endswith("a-arm64.apk"))


if __name__ == "__main__":
    unittest.main()
