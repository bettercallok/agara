from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Form, UploadFile
from pydantic import AwareDatetime

from app.features.thoughts import service as thoughts
from app.features.thoughts.api import read_upload
from app.voice.context import Context, Owner

from . import service
from .models import MessageOut, PersonIn, YesIn
from .show import show

router = APIRouter(prefix="/v1/chat/messages", tags=["chat"])


@router.post("", status_code=201)
async def say(
    ctx: Context,
    owner: Owner,
    jobs: BackgroundTasks,
    client_id: Annotated[UUID, Form(description="Made on the phone, so a resend is safe")],
    words: Annotated[str | None, Form()] = None,
    duration_ms: Annotated[int | None, Form()] = None,
    file: UploadFile | None = None,
) -> list[MessageOut]:
    """Say something to your agent, typed or as a voice note. Returns it, then the answer."""
    voice = await read_upload(file, "voice")
    new = service.NewMessage(client_id, words, voice, duration_ms)
    mine, answer, thought = await service.say(ctx, owner, new)
    if thought:
        jobs.add_task(thoughts.write_words, ctx, owner, thought.id)
    return [await show(ctx, message) for message in (mine, answer)]


@router.get("")
async def latest(
    ctx: Context, owner: Owner, since: AwareDatetime | None = None
) -> list[MessageOut]:
    """Oldest first. With `since`, only what came after it."""
    return [await show(ctx, message) for message in await ctx.chat.latest(owner, since)]


@router.get("/{message_id}")
async def get_message(ctx: Context, owner: Owner, message_id: UUID) -> MessageOut:
    return await show(ctx, await service.get(ctx, owner, message_id))


@router.post("/{message_id}/person")
async def choose_person(ctx: Context, owner: Owner, message_id: UUID, body: PersonIn) -> MessageOut:
    """Answer "Who do you mean?" by tapping a name."""
    return await show(ctx, await service.choose_person(ctx, owner, message_id, body.person_id))


@router.post("/{message_id}/yes")
async def say_yes(
    ctx: Context, owner: Owner, jobs: BackgroundTasks, message_id: UUID, body: YesIn
) -> MessageOut:
    """Agree to the plan on this card. Nothing reaches the other person before this."""
    message, thought = await service.say_yes(ctx, owner, message_id, body.words)
    if thought:
        jobs.add_task(thoughts.write_words, ctx, owner, thought.id)
    return await show(ctx, message)
