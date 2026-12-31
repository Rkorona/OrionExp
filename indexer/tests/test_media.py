from __future__ import annotations

import unittest

from orion_indexer.discovery.media import (
    add_media_metadata,
    extract_media_from_readme,
    fetch_repo_media,
)
from orion_indexer.publisher.orion import strip_debug_entries, to_app_item


class MediaTests(unittest.TestCase):
    def test_extracts_icon_and_screenshots_and_filters_badges(self):
        readme = """
        <img src="./assets/app_icon.png" alt="App Logo" width="96" />
        ![Release](https://img.shields.io/github/v/release/org/app)
        ![CI](https://example.com/badge.svg)
        ![Avatar](https://avatars.githubusercontent.com/u/12345)
        ![Star History](https://api.star-history.com/svg?repos=org/app)
        ![Home](https://github.com/org/app/blob/main/docs/shot1.png)
        <img src="docs/shot2.webp" alt="Settings" />
        ![Demo](docs/demo.gif)
        ![Attachment](https://github.com/user-attachments/assets/abc-123)
        """
        icon, shots = extract_media_from_readme(readme, "org/app")
        self.assertEqual(icon, "https://raw.githubusercontent.com/org/app/HEAD/assets/app_icon.png")
        self.assertEqual(shots, [
            "https://raw.githubusercontent.com/org/app/main/docs/shot1.png",
            "https://raw.githubusercontent.com/org/app/HEAD/docs/shot2.webp",
            "https://github.com/user-attachments/assets/abc-123",
        ])

    def test_fastlane_icon_takes_precedence(self):
        fastlane = "https://raw.githubusercontent.com/org/app/HEAD/fastlane/metadata/android/en-US/images/icon.png"
        media = fetch_repo_media(
            "org/app",
            exists=lambda url: url == fastlane,
            fetch_text=lambda url: "![logo](logo.png)\n![shot](shot1.png)",
        )
        self.assertEqual(media["icon"], fastlane)
        self.assertEqual(media["screenshots"], ["https://raw.githubusercontent.com/org/app/HEAD/shot1.png"])

    def test_to_app_item_never_uses_owner_avatar(self):
        record = {
            "id": "app:github:1",
            "name": "Demo",
            "description": "desc",
            "ownerAvatarUrl": "https://avatars.githubusercontent.com/u/99",
            "source": {"repository": "org/demo", "repositoryUrl": "https://github.com/org/demo"},
            "latestRelease": {
                "version": "1.0.0",
                "publishedAt": "2026-12-31T00:00:00Z",
                "assets": [{
                    "id": "asset:github:2",
                    "name": "demo.apk",
                    "url": "https://example.com/demo.apk",
                    "size": 1024 * 1024,
                    "abis": ["arm64-v8a"],
                }],
            },
        }
        item_no_media = to_app_item(record)
        self.assertEqual(item_no_media["icon"], "")
        self.assertNotIn("screenshots", item_no_media)

        checked, with_shots = add_media_metadata(
            [record],
            limit=10,
            fetcher=lambda repo: {
                "repo": repo,
                "icon": "https://raw.githubusercontent.com/org/demo/HEAD/icon.png",
                "screenshots": ["https://raw.githubusercontent.com/org/demo/HEAD/s1.png"],
            },
        )
        self.assertEqual((checked, with_shots), (1, 1))
        item = to_app_item(record)
        self.assertEqual(item["icon"], "https://raw.githubusercontent.com/org/demo/HEAD/icon.png")
        self.assertEqual(item["screenshots"], ["https://raw.githubusercontent.com/org/demo/HEAD/s1.png"])

    def test_strip_debug_entries_preserves_official(self):
        apps = [
            {"id": "official-1", "description": "[Debug build: updates may require reinstalling] keep me"},
            {"id": "oe-gh-1", "description": "[Debug build: updates may require reinstalling] drop me"},
            {"id": "oe-gh-2", "description": "normal app"},
        ]
        filtered = strip_debug_entries(apps)
        self.assertEqual([a["id"] for a in filtered], ["official-1", "oe-gh-2"])
