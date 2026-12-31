import unittest

from orion_indexer.discovery.pipeline import run
from orion_indexer.parsers.github_release import select_release


def release(day, name):
    return {"tag_name": f"v{day}", "published_at": f"2026-01-0{day}T00:00:00Z",
            "assets": [{"id": day, "name": name, "size": 1,
                        "browser_download_url": f"https://github.com/o/r/{name}"}]}


class Client:
    def get_repo(self, full_name):
        return {"id": 7, "full_name": full_name, "name": "r", "html_url": "https://github.com/o/r"}

    def list_releases(self, full_name):
        return [release(1, "app-debug.apk")]


class ManualTest(unittest.TestCase):
    def test_manual_repo_with_only_debug_build(self):
        result = run(Client(), [], [], manual=["o/r"], max_repos=1)
        self.assertEqual(result.errors, [])
        self.assertEqual(result.apps[0]["provenance"]["discoveryQuery"], "manual")
        self.assertEqual(result.apps[0]["verification"]["riskFlags"], ["debug_build"])

    def test_older_regular_build_beats_newer_debug(self):
        chosen, _ = select_release([release(2, "app-debug.apk"), release(1, "app.apk")], include_prereleases=False)
        self.assertEqual(chosen["tag_name"], "v1")


if __name__ == "__main__":
    unittest.main()
