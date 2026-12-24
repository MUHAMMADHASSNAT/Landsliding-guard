"""Safe photo uploads.

* size limit (settings.max_upload_mb), read in chunks
* must decode as a real JPEG / PNG / WebP image (Pillow), max 40 megapixels
* re-encoded to a fresh JPEG: drops EXIF (incl. GPS of the reporter's phone),
  embedded scripts and any trailing payload
* stored under a random name outside the web root; served through the API only
"""
from __future__ import annotations

import io
import secrets
from pathlib import Path

from fastapi import HTTPException, UploadFile
from PIL import Image

from .settings import settings

ALLOWED = {"JPEG", "PNG", "WEBP"}
Image.MAX_IMAGE_PIXELS = 40_000_000


async def save_photo(file: UploadFile) -> str:
    limit = settings.max_upload_mb * 1024 * 1024
    buf = io.BytesIO()
    while chunk := await file.read(1 << 16):
        buf.write(chunk)
        if buf.tell() > limit:
            raise HTTPException(413, f"photo larger than {settings.max_upload_mb} MB")
    data = buf.getvalue()
    if not data:
        raise HTTPException(400, "empty file")
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.verify()
        with Image.open(io.BytesIO(data)) as im:
            if im.format not in ALLOWED:
                raise HTTPException(415, "only JPEG, PNG or WebP photos are accepted")
            im = im.convert("RGB")
            im.thumbnail((2000, 2000))
            out = io.BytesIO()
            im.save(out, "JPEG", quality=85, optimize=True)
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001
        raise HTTPException(415, "file is not a valid image")
    name = secrets.token_hex(16) + ".jpg"
    d = Path(settings.upload_dir)
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_bytes(out.getvalue())
    return name


def photo_path(name: str) -> Path:
    if not name or len(name) != 36 or not name.endswith(".jpg") or not all(c in "0123456789abcdef" for c in name[:32]):
        raise HTTPException(404, "not found")
    p = Path(settings.upload_dir) / name
    if not p.exists():
        raise HTTPException(404, "not found")
    return p
