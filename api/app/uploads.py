"""Safe photo uploads.

* size limit (settings.max_upload_mb), read in chunks
* must decode as a real JPEG / PNG / WebP image (Pillow), max 40 megapixels
* re-encoded to a fresh JPEG: drops EXIF (incl. GPS of the reporter's phone),
  embedded scripts and any trailing payload
* stored in the database (photos table) under a random name; served through the API only
  (photos saved on disk by older versions under settings.upload_dir are still served)
"""
from __future__ import annotations

import io
import secrets
from pathlib import Path

from fastapi import HTTPException, UploadFile
from PIL import Image
from sqlalchemy.orm import Session

from .models import Photo
from .settings import settings

ALLOWED = {"JPEG", "PNG", "WEBP"}
Image.MAX_IMAGE_PIXELS = 40_000_000


async def save_photo(file: UploadFile, db: Session) -> str:
    """Validate, re-encode and add the photo to the session (committed by the caller)."""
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
    db.add(Photo(name=name, data=out.getvalue()))
    return name


def photo_bytes(name: str, db: Session) -> bytes:
    if not name or len(name) != 36 or not name.endswith(".jpg") or not all(c in "0123456789abcdef" for c in name[:32]):
        raise HTTPException(404, "not found")
    row = db.get(Photo, name)
    if row is not None:
        return row.data
    p = Path(settings.upload_dir) / name           # older versions stored photos on disk
    if p.exists():
        return p.read_bytes()
    raise HTTPException(404, "not found")
