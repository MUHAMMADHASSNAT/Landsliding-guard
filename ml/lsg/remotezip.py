"""Read a few members of a large remote ZIP using HTTP Range requests.

Used to inspect Landslide4Sense patches (band order, scaling) without downloading
the full 2.5 GB archive on a slow connection.
"""
from __future__ import annotations

import io
import zipfile

import requests

from .config import USER_AGENT


class HttpRangeFile(io.RawIOBase):
    def __init__(self, url: str, timeout: int = 120):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = USER_AGENT
        self.timeout = timeout
        r = self.s.head(url, allow_redirects=True, timeout=timeout)
        r.raise_for_status()
        self.url = r.url
        self.size = int(r.headers["Content-Length"])
        self.pos = 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, offset: int, whence: int = 0) -> int:
        self.pos = {0: offset, 1: self.pos + offset, 2: self.size + offset}[whence]
        return self.pos

    def read(self, n: int = -1) -> bytes:
        if n is None or n < 0:
            n = self.size - self.pos
        if n == 0 or self.pos >= self.size:
            return b""
        end = min(self.pos + n, self.size) - 1
        for attempt in range(5):
            try:
                r = self.s.get(self.url, headers={"Range": f"bytes={self.pos}-{end}"}, timeout=self.timeout)
                if r.status_code != 206:
                    raise RuntimeError(f"server ignored Range (HTTP {r.status_code})")
                data = r.content
                break
            except requests.RequestException:
                if attempt == 4:
                    raise
        self.pos += len(data)
        return data

    def readinto(self, b) -> int:  # type: ignore[override]
        data = self.read(len(b))
        b[: len(data)] = data
        return len(data)


def open_remote_zip(url: str) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BufferedReader(HttpRangeFile(url), buffer_size=1 << 20))
