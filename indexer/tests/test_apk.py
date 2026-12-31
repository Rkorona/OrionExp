import struct
import unittest

from orion_indexer.discovery.metadata import add_apk_metadata
from orion_indexer.parsers.apk import ApkError, parse_manifest


def chunk(kind, header, body):
    return struct.pack("<HHI", kind, header, 8 + len(body)) + body


def manifest():
    strings = ["", "versionCode", "package", "manifest", "com.example", "2.1"]
    data, offsets = b"", []
    for text in strings:
        offsets.append(len(data))
        data += struct.pack("<H", len(text)) + text.encode("utf-16-le") + b"\0\0"
    pool = struct.pack("<IIIII", len(strings), 0, 0, 28 + 4 * len(strings), 0)
    pool += struct.pack(f"<{len(strings)}I", *offsets) + data
    # String 0 is an obfuscated (empty) versionName, identified by its resource id only.
    resources = struct.pack("<II", 0x0101021C, 0x0101021B)
    attr = lambda name, raw, kind, value: struct.pack("<IIIHBBI", 0, name, raw, 8, 0, kind, value)
    none = 0xFFFFFFFF
    element = struct.pack("<IIIIHHHHHH", 0, none, none, 3, 20, 20, 3, 0, 0, 0)
    element += attr(0, 5, 3, 5) + attr(1, none, 0x10, 21) + attr(2, 4, 3, 4)
    return chunk(0x0003, 8, chunk(1, 28, pool) + chunk(0x0180, 8, resources) + chunk(0x0102, 16, element))


class ApkTest(unittest.TestCase):
    def test_manifest(self):
        self.assertEqual(parse_manifest(manifest()), {"packageName": "com.example", "versionName": "2.1", "versionCode": 21})
        with self.assertRaises(ApkError):
            parse_manifest(b"junk")

    def test_cache_and_retry(self):
        record = {"source": {"repository": "o/r"}, "verification": {},
                  "latestRelease": {"assets": [{"id": "a1", "format": "apk", "abis": [], "size": 1, "url": "u"}]}}
        def offline(url, size):
            raise OSError("offline")
        self.assertEqual(add_apk_metadata([record], limit=1, reader=offline), (0, 1))
        self.assertNotIn("apk", record)
        self.assertEqual(add_apk_metadata([record], limit=1, reader=lambda u, s: {"packageName": "p"}), (1, 0))
        self.assertEqual(add_apk_metadata([record], limit=1, reader=offline), (0, 0))


if __name__ == "__main__":
    unittest.main()
