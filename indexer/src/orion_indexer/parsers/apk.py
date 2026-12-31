"""Read packageName / versionName / versionCode from a remote APK with HTTP Range requests."""
from __future__ import annotations

import io
import struct
import urllib.request
import zipfile
import zlib
from http.client import HTTPException

BLOCK = 64 * 1024
MAX_MANIFEST = 8 * 1024 * 1024
MAX_BLOCKS = 256  # 16 MiB per APK
_RES_VERSION_CODE, _RES_VERSION_NAME = 0x0101021B, 0x0101021C


class ApkError(Exception):
    """The file cannot be parsed; retrying the same asset will not help."""


class RangeFile(io.RawIOBase):
    """Seekable read-only view of an https file, fetched block by block. Sends no credentials."""

    def __init__(self, url: str, size: int, timeout: float = 30.0):
        self.url, self.size, self.timeout = url, size, timeout
        self.pos = 0
        self.blocks: dict[int, bytes] = {}

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = offset + (0, self.pos, self.size)[whence]
        if self.pos < 0:
            raise OSError("negative seek")
        return self.pos

    def _fetch(self, start: int, end: int) -> bytes:
        request = urllib.request.Request(
            self.url, headers={"Range": f"bytes={start}-{end}", "User-Agent": "orion-indexer/0.1"})
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            if response.status != 206:
                raise OSError(f"range request not honoured (HTTP {response.status})")
            data = response.read(end - start + 1)
        if len(data) != end - start + 1:
            raise OSError("short range response")
        return data

    def read(self, count=-1):
        end = self.size if count is None or count < 0 else min(self.size, self.pos + count)
        out = bytearray()
        while self.pos < end:
            index, offset = divmod(self.pos, BLOCK)
            if index not in self.blocks:
                if len(self.blocks) >= MAX_BLOCKS:
                    raise ApkError("needs too much data")
                start = index * BLOCK
                self.blocks[index] = self._fetch(start, min(start + BLOCK, self.size) - 1)
            piece = self.blocks[index][offset:offset + end - self.pos]
            out += piece
            self.pos += len(piece)
        return bytes(out)


def _strings(chunk: bytes) -> list[str]:
    count, _, flags, start = struct.unpack_from("<IIII", chunk, 8)
    utf8 = flags & 0x100
    out = []
    for offset in struct.unpack_from(f"<{count}I", chunk, 28):
        at = start + offset
        if utf8:
            for _ in range(2):  # char count, then byte count
                length = chunk[at]
                at += 1
                if length & 0x80:
                    length = (length & 0x7F) << 8 | chunk[at]
                    at += 1
            out.append(chunk[at:at + length].decode("utf-8", "replace"))
        else:
            (length,) = struct.unpack_from("<H", chunk, at)
            at += 2
            if length & 0x8000:
                length = (length & 0x7FFF) << 16 | struct.unpack_from("<H", chunk, at)[0]
                at += 2
            out.append(chunk[at:at + length * 2].decode("utf-16-le", "replace"))
    return out


def parse_manifest(data: bytes) -> dict:
    """Parse the root <manifest> element of a binary AndroidManifest.xml."""
    try:
        if struct.unpack_from("<H", data)[0] != 0x0003:
            raise ApkError("not a binary manifest")
        strings, resources = [], []
        at = 8
        while at + 8 <= len(data):
            kind, header, size = struct.unpack_from("<HHI", data, at)
            if size < 8:
                raise ApkError("bad chunk")
            chunk = data[at:at + size]
            if kind == 0x0001:
                strings = _strings(chunk)
            elif kind == 0x0180:
                resources = struct.unpack_from(f"<{(size - header) // 4}I", chunk, header)
            elif kind == 0x0102:  # first start element is <manifest>
                if strings[struct.unpack_from("<I", chunk, header + 4)[0]] != "manifest":
                    raise ApkError("root element is not <manifest>")
                start, width, count = struct.unpack_from("<HHH", chunk, header + 8)
                info = {}
                for i in range(count):
                    pos = header + start + i * width
                    _, name, raw, _, _, value_type, value = struct.unpack_from("<IIIHBBI", chunk, pos)
                    res = resources[name] if name < len(resources) else 0
                    text = strings[raw] if raw != 0xFFFFFFFF else (strings[value] if value_type == 0x03 else None)
                    if strings[name] == "package" and res == 0 and text:
                        info["packageName"] = text
                    elif res == _RES_VERSION_NAME and text:
                        info["versionName"] = text
                    elif res == _RES_VERSION_CODE and value_type in (0x10, 0x11):
                        info["versionCode"] = value
                if "packageName" not in info:
                    raise ApkError("manifest has no package name")
                return info
            at += size
    except (struct.error, IndexError) as exc:
        raise ApkError(f"malformed manifest: {exc}") from exc
    raise ApkError("manifest element not found")


def read_apk(url: str, size: int) -> dict:
    """Raises ApkError for unparsable files and OSError for transport problems."""
    try:
        with zipfile.ZipFile(RangeFile(url, size)) as archive:
            entry = archive.getinfo("AndroidManifest.xml")
            if entry.file_size > MAX_MANIFEST:
                raise ApkError("manifest too large")
            return parse_manifest(archive.read(entry))
    except (zipfile.BadZipFile, zlib.error, KeyError, NotImplementedError, RuntimeError, EOFError) as exc:
        raise ApkError(f"bad archive: {exc!r}") from exc
    except HTTPException as exc:
        raise OSError(f"download failed: {exc!r}") from exc
