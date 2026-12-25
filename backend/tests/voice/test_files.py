import asyncio

import httpx
import pytest

from app.voice.files import LocalFiles, SupabaseFiles


def test_supabase_storage_calls():
    seen = []

    def handler(request):
        seen.append((request.method, request.url.path, request.headers.get("content-type")))
        if "/sign/" in request.url.path:
            return httpx.Response(200, json={"signedURL": "/object/sign/thoughts/a/v.webm?token=t"})
        return httpx.Response(200, content=b"voice")

    files = SupabaseFiles(
        "https://x.supabase.co/", "service", "thoughts", httpx.MockTransport(handler)
    )

    async def go():
        await files.put("a/v.webm", b"voice")
        return await files.get("a/v.webm"), await files.link("a/v.webm")

    data, link = asyncio.run(go())
    assert data == b"voice"
    assert link == "https://x.supabase.co/storage/v1/object/sign/thoughts/a/v.webm?token=t"
    assert seen[0] == ("POST", "/storage/v1/object/thoughts/a/v.webm", "audio/webm")


def test_local_files_stay_in_their_folder(tmp_path):
    with pytest.raises(ValueError):
        asyncio.run(LocalFiles(tmp_path / "files").get("../secret.jpg"))
