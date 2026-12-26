from uuid import UUID

from fastapi import APIRouter
from pydantic import AwareDatetime, BaseModel

from app.voice.context import Context, Owner
from app.voice.errors import Refused

from . import agents, service
from .models import Moment

router = APIRouter(prefix="/v1/moments", tags=["moments"])


class AnswerIn(BaseModel):
    # Empty when none of the times suit. The two agents then look for others.
    start: AwareDatetime | None
    # Which times they were looking at, so that newer ones are not turned down unseen.
    round: int | None = None


class MeetLinkIn(BaseModel):
    url: str


@router.post("/{moment_id}/answer", status_code=204)
async def answer(ctx: Context, owner: Owner, moment_id: UUID, body: AnswerIn) -> None:
    """Choose a time you were offered, or say that none suits. The first answer counts."""
    moment = await _asked_of(ctx, owner, moment_id)
    if body.start:
        await service.answer(ctx, moment, body.start)
    elif body.round in (None, moment.round):
        await agents.none_suit(ctx, moment)


@router.post("/{moment_id}/decline", status_code=204)
async def decline(ctx: Context, owner: Owner, moment_id: UUID) -> None:
    """Not this time. The agents stop looking."""
    await service.answer(ctx, await _asked_of(ctx, owner, moment_id), None)


@router.post("/{moment_id}/later", status_code=204)
async def look_later(ctx: Context, owner: Owner, moment_id: UUID) -> None:
    """No time was left, so look past the days you first gave."""
    moment = await service.get(ctx, owner, moment_id)
    if owner != moment.asker_id:
        raise Refused("Only the person who asked can suggest other days.")
    await agents.look_later(ctx, moment)


@router.put("/{moment_id}/allow", status_code=204)
async def allow(ctx: Context, owner: Owner, moment_id: UUID) -> None:
    """Let your agent agree with this person by itself, now and from now on."""
    await agents.allow(ctx, await _asked_of(ctx, owner, moment_id))


@router.delete("/{moment_id}/allow", status_code=204)
async def ask_me_again(ctx: Context, owner: Owner, moment_id: UUID) -> None:
    """Take that back. What is already agreed stays."""
    await agents.ask_me_again(ctx, await _asked_of(ctx, owner, moment_id))


async def _asked_of(ctx: Context, owner: UUID, moment_id: UUID) -> Moment:
    moment = await service.get(ctx, owner, moment_id)
    if owner != moment.other_id:
        raise Refused("Only the person you asked can answer this.")
    return moment


@router.put("/{moment_id}/meet-link", status_code=204)
async def add_meet_link(ctx: Context, owner: Owner, moment_id: UUID, body: MeetLinkIn) -> None:
    """Paste a Google Meet link for both of you, when no calendar made one."""
    await service.add_meet_link(ctx, await service.get(ctx, owner, moment_id), body.url)
