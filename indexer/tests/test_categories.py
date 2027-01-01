import unittest

from orion_indexer.publisher.categories import from_fdroid, from_github


class CategoryTests(unittest.TestCase):
    def test_fdroid_prefers_narrow_category(self):
        self.assertEqual(from_fdroid(["Internet", "Browser"]), "Browsers")
        self.assertEqual(from_fdroid(["Security", "Messaging"]), "Social")
        self.assertEqual(from_fdroid(["Local Media Player", "Multimedia"], "A music player"), "Music")
        self.assertEqual(from_fdroid(["System"]), "Utility")
        self.assertEqual(from_fdroid([]), "Utility")

    def test_github_topics_and_text(self):
        self.assertEqual(from_github("Foo", "A client", ["music-player"]), "Music")
        self.assertEqual(from_github("Kazumi", "番剧采集APP，支持流媒体在线观看", []), "Anime")
        self.assertEqual(from_github("x", "支持git的工具", []), "Development")
        self.assertEqual(from_github("digital", "legitimate tool", []), "Utility")

    def test_privacy_claim_is_a_fallback(self):
        self.assertEqual(from_github("x", "Privacy-friendly calorie tracker", ["privacy"]), "Health")
        self.assertEqual(from_github("x", "Privacy-friendly tool", []), "Privacy")
