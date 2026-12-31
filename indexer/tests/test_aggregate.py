import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from orion_indexer.publisher import orion
from orion_indexer.publisher.catalog import CatalogError
from orion_indexer.publisher.orion import check_official, merge

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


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
        self.assertEqual(stats, {"official": 1, "added": 1, "duplicate": 1, "low_stars": 1, "restricted": 0})
        self.assertIs(apps[0], official[0])
        item = apps[1]
        self.assertEqual((item["id"], item["githubRepo"], item["size"]), ("oe-gh-3", "o/new", "1.0 MB"))
        self.assertEqual([v["arch"] for v in item["variants"]], ["ARMv8a", "x86"])
        self.assertTrue(item["downloadUrl"].endswith("a-arm64.apk"))

    def test_patching_projects_are_not_added(self):
        apps, stats = merge([], [record(1, "o/revanced-manager", 99)], min_stars=5)
        self.assertEqual((apps, stats["restricted"]), ([], 1))

    def test_dedupe_report(self):
        official = load("official-apps.json")
        first = next(a for a in official if a.get("githubRepo") and a.get("packageName"))
        same_repo = record(1, first["githubRepo"], 50)
        same_package = record(2, "o/fork", 40) | {"apk": {"packageName": first["packageName"]}}
        skipped = []
        merge(official, [same_repo, same_package], min_stars=5, skipped=skipped)
        self.assertEqual([(s["reason"], s["matchedId"]) for s in skipped],
                         [("repository", first["id"]), ("package", first["id"])])


class SchemaTest(unittest.TestCase):
    def test_official_sample_passes(self):
        check_official(load("official-apps.json"), load("official-config.json"))

    def test_renamed_or_retyped_field_is_refused(self):
        config = load("official-config.json")
        renamed = [{("repo" if k == "githubRepo" else k): v for k, v in a.items()}
                   for a in load("official-apps.json")]
        retyped = [a | {"version": 1} for a in load("official-apps.json")]
        for apps in (renamed, retyped):
            with self.assertRaises(CatalogError):
                check_official(apps, config)


class UpdateFailureTest(unittest.TestCase):
    def test_previous_output_survives(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "apps.json").write_text("previous", encoding="utf-8")
            (out / "bad.json").write_text("{not json", encoding="utf-8")
            args = ["--base-url", "https://example.invalid", "--output-dir", tmp,
                    "--official-config", str(FIXTURES / "official-config.json"),
                    "--official-notice", str(out / "apps.json"),
                    "--official-license", str(out / "apps.json")]
            with mock.patch.object(orion, "load_catalog", return_value={"apps": []}):
                for source in (out / "missing.json", out / "bad.json"):
                    with self.assertLogs("orion_aggregate", "ERROR"):
                        self.assertEqual(orion.main([*args, "--official-apps", str(source)]), 2)
            self.assertEqual((out / "apps.json").read_text(encoding="utf-8"), "previous")


if __name__ == "__main__":
    unittest.main()
