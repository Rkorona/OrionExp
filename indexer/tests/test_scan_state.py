import unittest
from datetime import datetime, timezone

from orion_indexer.config import Query
from orion_indexer.discovery.pipeline import run


class Client:
    """Repo 1 never has an APK; repo 2 must still get its turn."""

    def __init__(self):
        self.asked = []

    def search_repositories(self, expression, **_):
        return [{"id": i, "full_name": f"o/r{i}", "html_url": f"https://github.com/o/r{i}"} for i in (1, 2)]

    def list_releases(self, full_name):
        self.asked.append(full_name)
        return []


class ScanStateTest(unittest.TestCase):
    def test_repo_without_apk_does_not_keep_its_slot(self):
        client, state = Client(), {}
        for day in (1, 2, 3):
            run(client, [Query("q", "x")], [], max_repos=1, scan_state=state,
                now=datetime(2026, 1, day, tzinfo=timezone.utc))
        self.assertEqual(client.asked, ["o/r1", "o/r2", "o/r1"])


if __name__ == "__main__":
    unittest.main()
