import uuid

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from PIL import Image
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from agara.api.deps import DB, Me
from agara.files import MAX_BYTES, check_voice, clean_photo
from agara.models import Media

router = APIRouter(prefix="/api/media", tags=["media"])


async def read_body(request: Request, limit: int) -> bytes:
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise HTTPException(413, "That file is too large.")
    return bytes(data)


@router.post("/photo", status_code=201)
async def upload_photo(request: Request, me: Me, db: DB) -> dict[str, uuid.UUID]:
    raw = await read_body(request, 10 * 1024 * 1024)
    try:
        data = await run_in_threadpool(clean_photo, raw)
    except (OSError, ValueError, Image.DecompressionBombError) as e:
        raise HTTPException(422, "Use a JPEG, PNG or WebP photo.") from e
    return await _save(db, Media(owner_id=me.id, kind="photo", mime="image/jpeg", data=data))


@router.post("/voice", status_code=201)
async def upload_voice(request: Request, me: Me, db: DB) -> dict[str, uuid.UUID]:
    mime = request.headers.get("content-type", "").split(";")[0].strip()
    data = await read_body(request, MAX_BYTES)
    try:
        check_voice(data, mime)
    except ValueError as e:
        raise HTTPException(422, "Use a WebM, Ogg or MP4 voice note.") from e
    return await _save(db, Media(owner_id=me.id, kind="voice", mime=mime, data=data))


async def _save(db: DB, media: Media) -> dict[str, uuid.UUID]:
    db.add(media)
    await db.commit()
    return {"id": media.id}


async def owned(db: DB, user_id: uuid.UUID, media_id: uuid.UUID | None, kind: str) -> None:
    """Refuse an id that is not this user's own upload."""
    if media_id is None:
        return
    found = await db.scalar(
        select(Media.id).where(Media.id == media_id, Media.owner_id == user_id, Media.kind == kind)
    )
    if found is None:
        raise HTTPException(422, f"That {kind} was not found.")


async def serve(db: DB, media_id: uuid.UUID | None) -> Response:
    row = (await db.execute(select(Media.data, Media.mime).where(Media.id == media_id))).one_or_none()
    if row is None:
        raise HTTPException(404)
    return Response(row.data, media_type=row.mime, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{media_id}")
async def get_media(media_id: uuid.UUID, me: Me, db: DB) -> Response:
    media = await db.get(Media, media_id)
    if media is None or media.owner_id != me.id:
        raise HTTPException(404)
    return await serve(db, media_id)
