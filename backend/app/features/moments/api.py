from uuid import UUID

from fastapi import APIRouter
from pydantic import AwareDatetime, BaseModel

from app.voice.context import Context, Owner
from app.voice.errors import Refused

from . import service

router = APIRouter(prefix="/v1/moments", tags=["moments"])


class AnswerIn(BaseModel):
    # Empty when none of the times suit.
    start: AwareDatetime | None


class MeetLinkIn(BaseModel):
    url: str


@router.post("/{moment_id}/answer", status_code=204)
async def answer(ctx: Context, owner: Owner, moment_id: UUID, body: AnswerIn) -> None:
    """Choose a time you were offered, or say that none suits. The first answer counts."""
    moment = await service.get(ctx, owner, moment_id)
    if owner != moment.other_id:
        raise Refused("Only the person you asked can choose the time.")
    await service.answer(ctx, moment, body.start)


@router.put("/{moment_id}/meet-link", status_code=204)
async def add_meet_link(ctx: Context, owner: Owner, moment_id: UUID, body: MeetLinkIn) -> None:
    """Paste a Google Meet link for both of you, when no calendar made one."""
    await service.add_meet_link(ctx, await service.get(ctx, owner, moment_id), body.url)
