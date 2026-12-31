"""Offline replay of real release asset names (tests/fixtures/asset-replay.tsv).

Columns: repository, tag, asset names. Any change in what the filter drops must be
reviewed and reflected in EXPECTED_DROPPED.
"""
import unittest
from pathlib import Path

from orion_indexer.parsers.github_release import filter_assets

CORPUS = Path(__file__).parent / "fixtures" / "asset-replay.tsv"
EXPECTED_DROPPED = {
    ("P6g9YHK6/Miroir", "Miroir-v3.2.1-debug.apk"),
    ("Bifacial02/Pixel-Watch-Stem-Remapper", "PixelStemRemapper-v0.9.2-watch.apk"),
}


def kept(*names):
    return [a["name"] for a in filter_assets([{"name": n} for n in names])]


class AssetReplayTest(unittest.TestCase):
    def test_corpus(self):
        dropped = set()
        for line in CORPUS.read_text(encoding="utf-8").splitlines():
            repo, _tag, *names = line.split("\t")
            remaining = kept(*names)
            self.assertTrue(remaining, f"{repo}: every asset was dropped")
            dropped.update((repo, n) for n in set(names) - set(remaining))
        self.assertEqual(dropped, EXPECTED_DROPPED)

    def test_rules(self):
        self.assertEqual(kept("app-debug.apk"), ["app-debug.apk"])
        self.assertEqual(kept("app.apk", "app-debug.apk"), ["app.apk"])
        self.assertEqual(kept("tool-alpine3.19-aarch64.apk", "tool-linux-amd64.apk"), [])
        self.assertEqual(kept("player-tv.apk"), ["player-tv.apk"])
        self.assertEqual(kept("player.apk", "player-tv.apk"), ["player.apk"])
        for name in ("LinuxDeploy.apk", "app-arm32.apk", "Debugger.apk"):
            self.assertEqual(kept(name), [name])


if __name__ == "__main__":
    unittest.main()
