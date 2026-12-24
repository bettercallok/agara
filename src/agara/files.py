"""Checks on uploaded photos and voice notes."""

import io

from PIL import Image, ImageOps

MAX_BYTES = 2 * 1024 * 1024
VOICE_TYPES = {
    "audio/webm": lambda b: b[:4] == b"\x1aE\xdf\xa3",
    "audio/ogg": lambda b: b[:4] == b"OggS",
    "audio/mp4": lambda b: b[4:8] == b"ftyp",
}
Image.MAX_IMAGE_PIXELS = 50_000_000


def check_voice(data: bytes, mime: str) -> None:
    if len(data) > MAX_BYTES or mime not in VOICE_TYPES or not VOICE_TYPES[mime](data):
        raise ValueError("not a supported voice note")


def clean_photo(data: bytes) -> bytes:
    """Re-encode to a small JPEG. This also drops hidden data such as where the photo was taken."""
    image = ImageOps.exif_transpose(Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]))
    image.thumbnail((640, 640))
    out = io.BytesIO()
    image.convert("RGB").save(out, "JPEG", quality=85)
    return out.getvalue()
