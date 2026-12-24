"""Robust file download with retries, resume and size check.

Every download is appended to data/raw/download_log.csv (UTC time, url, file, bytes,
status) so DATA.md can cite the real download date.
"""
from __future__ import annotations

import csv
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from .config import ROOT, RAW, USER_AGENT

LOG = RAW / "download_log.csv"


def _log(url: str, dest: Path, size: int, status: str) -> None:
    new = not LOG.exists()
    try:
        rel = dest.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        rel = str(dest)
    with LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["utc_time", "url", "file", "bytes", "status"])
        w.writerow([datetime.now(timezone.utc).isoformat(timespec="seconds"), url, rel, size, status])


def download(url: str, dest: Path, expected_size: int | None = None, retries: int = 6,
             timeout: int = 120, headers: dict | None = None) -> Path:
    """Download url to dest, resuming partial files with HTTP Range when possible.

    Raises RuntimeError after all retries fail. Never writes a placeholder on failure.
    """
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and (expected_size is None or dest.stat().st_size == expected_size):
        return dest
    h = {"User-Agent": USER_AGENT, **(headers or {})}
    part = dest.with_suffix(dest.suffix + ".part")
    last_err = None
    for attempt in range(1, retries + 1):
        have = part.stat().st_size if part.exists() else 0
        hh = dict(h)
        if have:
            hh["Range"] = f"bytes={have}-"
        try:
            with requests.get(url, headers=hh, stream=True, timeout=timeout, allow_redirects=True) as r:
                if r.status_code == 416:  # already complete
                    break
                if r.status_code not in (200, 206):
                    raise RuntimeError(f"HTTP {r.status_code}")
                ctype = r.headers.get("content-type", "")
                if "text/html" in ctype and not str(dest).endswith((".html", ".htm")):
                    raise RuntimeError(f"got HTML instead of data ({ctype})")
                mode = "ab" if r.status_code == 206 else "wb"
                with part.open(mode) as f:
                    for chunk in r.iter_content(1 << 16):
                        f.write(chunk)
            if expected_size and part.stat().st_size != expected_size:
                raise RuntimeError(f"size {part.stat().st_size} != expected {expected_size}")
            break
        except Exception as e:  # noqa: BLE001 - retry on anything network-ish
            last_err = e
            time.sleep(min(5 * attempt, 30))
    else:
        _log(url, dest, part.stat().st_size if part.exists() else 0, f"FAILED: {last_err}")
        raise RuntimeError(f"download failed after {retries} tries: {url}: {last_err}")
    part.replace(dest)
    _log(url, dest, dest.stat().st_size, "ok")
    return dest
