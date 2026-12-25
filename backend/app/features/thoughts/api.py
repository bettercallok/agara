from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Form, UploadFile

from app.voice.context import Context, Owner
from app.voice.errors import Refused
from app.voice.media import MAX_PHOTO_BYTES, MAX_VOICE_BYTES

from . import service
from .models import Kind, ThoughtOut, WordsIn

router = APIRouter(prefix="/v1/thoughts", tags=["thoughts"])


async def read_upload(file: UploadFile | None, kind: Kind) -> bytes | None:
    if file is None or kind == "text":
        return None
    limit = MAX_VOICE_BYTES if kind == "voice" else MAX_PHOTO_BYTES
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise Refused("That file is too large.")
    return data


@router.post("", status_code=201)
async def create_thought(
    ctx: Context,
    owner: Owner,
    jobs: BackgroundTasks,
    person_id: Annotated[UUID, Form()],
    kind: Annotated[Kind, Form()],
    client_id: Annotated[UUID, Form(description="Made on the phone, so a resend is safe")],
    words: Annotated[str | None, Form(description="The line, or a photo's caption")] = None,
    duration_ms: Annotated[int | None, Form()] = None,
    file: UploadFile | None = None,
) -> ThoughtOut:
    """Keep a thought. It reaches nobody until a link is made for it."""
    new = service.NewThought(
        person_id=person_id,
        kind=kind,
        client_id=client_id,
        words=words,
        file=await read_upload(file, kind),
        duration_ms=duration_ms,
    )
    thought, is_new = await service.create(ctx, owner, new)
    if is_new:
        jobs.add_task(service.write_words, ctx, owner, thought.id)
    return await service.show(ctx, thought)


@router.get("")
async def list_thoughts(
    ctx: Context, owner: Owner, person_id: UUID | None = None, reply_to: UUID | None = None
) -> list[ThoughtOut]:
    """Newest first: both what you sent and the replies that arrived."""
    found = await ctx.thoughts.list(owner, person_id, reply_to)
    return [await service.show(ctx, thought) for thought in found]


@router.get("/{thought_id}")
async def get_thought(ctx: Context, owner: Owner, thought_id: UUID) -> ThoughtOut:
    return await service.show(ctx, await service.get(ctx, owner, thought_id))


@router.patch("/{thought_id}")
async def correct_words(
    ctx: Context, owner: Owner, jobs: BackgroundTasks, thought_id: UUID, body: WordsIn
) -> ThoughtOut:
    """Fix what we misheard. The words are translated and read aloud again."""
    thought = await service.correct_words(ctx, owner, thought_id, body.words)
    jobs.add_task(service.write_words, ctx, owner, thought_id)
    return await service.show(ctx, thought)


@router.post("/{thought_id}/words", status_code=202)
async def try_words_again(
    ctx: Context, owner: Owner, jobs: BackgroundTasks, thought_id: UUID
) -> ThoughtOut:
    """Try again after Sarvam was unreachable."""
    before = await service.get(ctx, owner, thought_id)
    thought = await service.try_words_again(ctx, owner, thought_id)
    if thought.revision != before.revision:
        jobs.add_task(service.write_words, ctx, owner, thought_id)
    return await service.show(ctx, thought)


@router.post("/{thought_id}/opened")
async def mark_opened(ctx: Context, owner: Owner, thought_id: UUID) -> ThoughtOut:
    """You listened to a reply. Your own thoughts are marked when the guest opens them."""
    thought = await service.get(ctx, owner, thought_id)
    if thought.from_side == "them":
        thought = await service.mark_opened(ctx, thought)
    return await service.show(ctx, thought)
