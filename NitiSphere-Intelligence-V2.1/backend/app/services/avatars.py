"""Profile picture validation and processing (Pillow). Pictures are re-encoded, never stored as uploaded."""
import io

from fastapi import HTTPException
from PIL import Image, ImageOps

from app.core.config import get_settings

ALLOWED = {"PNG", "JPEG", "WEBP"}
SIZE = 256


def process_avatar(data: bytes) -> bytes:
    if not data:
        raise HTTPException(422, "The image file is empty")
    if len(data) > get_settings().MAX_AVATAR_KB * 1024:
        raise HTTPException(413, f"Image is too large (maximum {get_settings().MAX_AVATAR_KB} KB)")
    try:
        img = Image.open(io.BytesIO(data))
        fmt = img.format
        img.verify()
        img = Image.open(io.BytesIO(data))
    except Exception:
        raise HTTPException(422, "The file is not a valid image")
    if fmt not in ALLOWED:
        raise HTTPException(422, "Only PNG, JPEG or WebP images are allowed")
    if img.width * img.height > 40_000_000:
        raise HTTPException(422, "Image dimensions are too large")
    img = ImageOps.exif_transpose(img).convert("RGBA")
    img = ImageOps.fit(img, (SIZE, SIZE), Image.LANCZOS)  # centre-crop square (client may have pre-cropped)
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)  # re-encode: strips EXIF/metadata and any embedded payloads
    return out.getvalue()
