"""Private storage for voice notes and photos. Every link stops working after 10 minutes."""

import asyncio
import hashlib
import hmac
import secrets
import time
from pathlib import Path
from typing import Protocol
from urllib.parse import quote

import httpx

LINK_SECONDS = 600

MIME = {
    ".webm": "audio/webm",
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".aac": "audio/aac",
    ".jpg": "image/jpeg",
}


def mime_of(path: str) -> str:
    return MIME[Path(path).suffix]


class Files(Protocol):
    async def put(self, path: str, data: bytes) -> None: ...
    async def get(self, path: str) -> bytes: ...
    async def link(self, path: str) -> str: ...


class LocalFiles:
    """Files on this computer, for development and tests."""

    def __init__(self, root: Path):
        self.root = root.resolve()
        self._key = secrets.token_bytes(32)

    async def put(self, path: str, data: bytes) -> None:
        full = self._full(path)
        await asyncio.to_thread(full.parent.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(full.write_bytes, data)

    async def get(self, path: str) -> bytes:
        return await asyncio.to_thread(self._full(path).read_bytes)

    async def link(self, path: str) -> str:
        until = int(time.time()) + LINK_SECONDS
        return f"/v1/files/{quote(path)}?until={until}&sig={self._sign(path, until)}"

    def open(self, path: str, until: int, sig: str) -> Path | None:
        """The file behind a link, or None if the link is wrong or has expired."""
        if until < time.time() or not hmac.compare_digest(sig, self._sign(path, until)):
            return None
        full = self._full(path)
        return full if full.is_file() else None

    def _sign(self, path: str, until: int) -> str:
        return hmac.new(self._key, f"{until}:{path}".encode(), hashlib.sha256).hexdigest()

    def _full(self, path: str) -> Path:
        full = (self.root / path).resolve()
        if not full.is_relative_to(self.root):
            raise ValueError("path leaves the storage folder")
        return full


class SupabaseFiles:
    """A private Supabase Storage bucket. The service key stays on the server."""

    def __init__(
        self,
        url: str,
        service_key: str,
        bucket: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._base = f"{url.rstrip('/')}/storage/v1"
        self._bucket = bucket
        self._http = httpx.AsyncClient(
            headers={"Authorization": f"Bearer {service_key}", "apikey": service_key},
            timeout=15,
            transport=transport,
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def put(self, path: str, data: bytes) -> None:
        response = await self._http.post(
            f"{self._base}/object/{self._bucket}/{quote(path)}",
            content=data,
            headers={"Content-Type": mime_of(path), "x-upsert": "true"},
        )
        response.raise_for_status()

    async def get(self, path: str) -> bytes:
        response = await self._http.get(f"{self._base}/object/{self._bucket}/{quote(path)}")
        response.raise_for_status()
        return response.content

    async def link(self, path: str) -> str:
        response = await self._http.post(
            f"{self._base}/object/sign/{self._bucket}/{quote(path)}",
            json={"expiresIn": LINK_SECONDS},
        )
        response.raise_for_status()
        return self._base + response.json()["signedURL"]
