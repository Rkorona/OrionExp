import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from orion_indexer.config import ConfigError, Query, load_queries
from orion_indexer.discovery.pipeline import run
from orion_indexer.parsers.github_release import infer_abis, parse_asset, select_release
from orion_indexer.providers.github import GitHubClient, GitHubError, RateLimitExceeded, Response
from orion_indexer.publisher.catalog import CatalogError, build_catalog, load_catalog, write_json

NOW = datetime(2026, 12, 31, tzinfo=timezone.utc)


def response(status=200, data=None, **headers):
    return Response(status, {k.replace("_", "-"): v for k, v in headers.items()}, json.dumps(data).encode())


def client(replies, **kwargs):
    calls, sleeps = [], []

    def transport(url, headers, timeout):
        calls.append((url, dict(headers)))
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    kwargs.setdefault("sleep", sleeps.append)
    return GitHubClient(transport=transport, clock=lambda: 1000.0, **kwargs), calls, sleeps


def asset(name="app-arm64-v8a.apk", **extra):
    return {"id": 7, "name": name, "size": 10, "browser_download_url": f"https://github.com/o/r/releases/download/v1/{name}", **extra}


def release(tag="v1.0", published="2026-12-01T00:00:00Z", assets=None, **extra):
    return {"tag_name": tag, "published_at": published, "assets": [asset()] if assets is None else assets, **extra}


REPO = {"id": 1, "name": "r", "full_name": "o/r", "html_url": "https://github.com/o/r"}
QUERY = [Query("q", "topic:android")]


def search(*repos):
    return response(data={"items": list(repos)})


class ParserTests(unittest.TestCase):
    def test_abis(self):
        self.assertEqual(infer_abis("a-x86_64.apk"), ["x86_64"])
        self.assertEqual(infer_abis("a-x86.apk"), ["x86"])
        self.assertEqual(infer_abis("a_arm64-v8a.apk"), ["arm64-v8a"])
        self.assertEqual(infer_abis("a-armeabi-v7a.apk"), ["armeabi-v7a"])
        self.assertEqual(infer_abis("app-release.apk"), [])

    def test_asset_filtering_and_digest(self):
        self.assertIsNone(parse_asset(asset("source.zip")))
        self.assertIsNone(parse_asset(asset(state="new")))
        self.assertIsNone(parse_asset({**asset(), "browser_download_url": "http://evil.example/a.apk"}))
        self.assertEqual(parse_asset(asset(digest="sha256:" + "A" * 64))["sha256"], "a" * 64)
        self.assertIsNone(parse_asset(asset(digest="md5:abc"))["sha256"])

    def test_release_selection(self):
        releases = [
            release("v3", "2026-12-03T00:00:00Z", draft=True),
            release("v2", "2026-12-02T00:00:00Z", prerelease=True),
            release("v1.5", "2026-12-02T00:00:00Z", assets=[]),
            release("v1"),
        ]
        self.assertEqual(select_release(releases, include_prereleases=False)[0]["tag_name"], "v1")
        self.assertEqual(select_release(releases, include_prereleases=True)[0]["tag_name"], "v2")


class NewProjectTests(unittest.TestCase):
    def test_own_quota_and_quality_gate(self):
        queries = [Query("q", "topic:android"), Query("n", "topic:android stars:3..19", new_projects=True)]
        good = {**REPO, "id": 2, "full_name": "o/good", "license": {"key": "mit"}, "description": "d"}
        bare = {**REPO, "id": 3, "full_name": "o/bare"}
        c, _, _ = client([search(REPO), search(good, bare), response(data=[release()]),
                          response(data=[release()]), response(data=[release()])])
        result = run(c, queries, [], max_repos=1, max_new=2, now=NOW)
        self.assertEqual({a["id"] for a in result.apps}, {"app:github:1", "app:github:2"})


class ClientTests(unittest.TestCase):
    def test_etag_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            c, calls, _ = client([response(data=[1], etag='"x"'), response(304)], cache_dir=Path(tmp))
            self.assertEqual(c.get_json("/a"), [1])
            self.assertEqual(c.get_json("/a"), [1])
            self.assertEqual(calls[1][1]["If-None-Match"], '"x"')

    def test_retry_after_sleeps_once(self):
        c, _, sleeps = client([response(429, retry_after="5"), response(data=[])])
        self.assertEqual(c.get_json("/a"), [])
        self.assertEqual(sleeps, [5.0])

    def test_long_reset_aborts(self):
        c, _, _ = client([response(403, x_ratelimit_remaining="0", x_ratelimit_reset="99999")])
        with self.assertRaises(RateLimitExceeded):
            c.get_json("/a")

    def test_plain_403_is_not_rate_limit(self):
        c, calls, _ = client([response(403, {"message": "Repository access blocked"})])
        with self.assertRaises(GitHubError) as ctx:
            c.get_json("/a")
        self.assertNotIsInstance(ctx.exception, RateLimitExceeded)
        self.assertEqual(len(calls), 1)

    def test_network_and_server_retries(self):
        c, _, sleeps = client([OSError("boom"), response(502), response(data=[])])
        self.assertEqual(c.get_json("/a"), [])
        self.assertEqual(sleeps, [1, 2])


class PipelineTests(unittest.TestCase):
    def first_run(self):
        c, _, _ = client([search(REPO), response(data=[release()])])
        return run(c, QUERY, [], now=NOW)

    def test_end_to_end_and_catalog_roundtrip(self):
        result = self.first_run()
        self.assertEqual((result.added, result.partial), (1, False))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.json"
            write_json(build_catalog(result.apps, [], now="2026-12-31T00:00:00Z"), path)
            self.assertEqual(load_catalog(path)["manifest"]["appCount"], 1)
            path.write_text(path.read_text().replace('"o/r"', '"o/x"'))
            with self.assertRaises(CatalogError):
                load_catalog(path)

    def test_transient_failure_keeps_old_record(self):
        old = self.first_run().apps
        c, _, _ = client([search(REPO), response(403, {"message": "nope"})])
        result = run(c, QUERY, old, now=NOW)
        self.assertEqual(result.apps, old)
        self.assertTrue(result.partial)

    def test_gone_or_no_assets_removes_record(self):
        old = self.first_run().apps
        for reply in (response(404), response(data=[])):
            c, _, _ = client([search(REPO), reply])
            self.assertEqual(run(c, QUERY, old, now=NOW).apps, [])


class ConfigTests(unittest.TestCase):
    def test_published_schema_matches_packaged_one(self):
        root = Path(__file__).parent.parent
        packaged = root / "src/orion_indexer/app-record.schema.json"
        self.assertEqual(packaged.read_text(), (root.parent / "schemas/app-record.schema.json").read_text())

    def test_bundled_queries_load(self):
        self.assertTrue(load_queries(Path(__file__).parent.parent / "queries"))

    def test_rejects_bad_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "q.yml"
            for body in ("max_results: 0", "max_results: true", "surprise: 1", "sort: forks"):
                path.write_text(f"queries:\n  - id: a\n    expression: x\n    {body}\n")
                with self.assertRaises(ConfigError):
                    load_queries(path)


if __name__ == "__main__":
    unittest.main()
