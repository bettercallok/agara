"""Checks on what people upload. The type is read from the bytes, never from the browser."""

import asyncio
import io

from PIL import Image, ImageOps, UnidentifiedImageError

from .errors import Refused

MAX_VOICE_BYTES = 4 * 1024 * 1024
MAX_PHOTO_BYTES = 12 * 1024 * 1024
MAX_PHOTO_SIDE = 1600
MAX_PHOTO_PIXELS = 60_000_000


def voice_extension(data: bytes) -> str:
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return ".webm"
    if data[4:8] == b"ftyp":
        return ".m4a"
    if data[:4] == b"OggS":
        return ".ogg"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return ".wav"
    if data[:3] == b"ID3" or data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return ".mp3"
    if data[:2] in (b"\xff\xf1", b"\xff\xf9"):
        return ".aac"
    raise Refused("We couldn't read that recording. Please record it again.")


async def clean_photo(data: bytes) -> bytes:
    """A smaller JPEG with nothing hidden in it: phones store the place a photo was taken."""
    return await asyncio.to_thread(_clean_photo, data)


def _clean_photo(data: bytes) -> bytes:
    try:
        with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > MAX_PHOTO_PIXELS:
                raise Refused("That photo is too large. Please pick a smaller one.")
            image = ImageOps.exif_transpose(image).convert("RGB")
            image.thumbnail((MAX_PHOTO_SIDE, MAX_PHOTO_SIDE))
            # A fresh image carries over the pixels and none of the metadata.
            clean = Image.new("RGB", image.size)
            clean.paste(image)
            out = io.BytesIO()
            clean.save(out, "JPEG", quality=82, optimize=True, progressive=True)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise Refused("We couldn't open that photo. Please try a JPEG or PNG.") from None
