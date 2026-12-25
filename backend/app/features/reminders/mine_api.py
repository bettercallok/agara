from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from app.voice.context import Context, Owner

from . import mine

router = APIRouter(prefix="/v1/reminders", tags=["reminders"])


class ReminderOut(BaseModel):
    id: UUID
    what: str
    at: datetime | None


@router.get("")
async def still_open(ctx: Context, owner: Owner) -> list[ReminderOut]:
    """Everything not done yet. The ones with a time come first, soonest first."""
    return [ReminderOut(id=r.id, what=r.what, at=r.at) for r in await ctx.reminders.open(owner)]


@router.post("/{reminder_id}/done", status_code=204)
async def finish(ctx: Context, owner: Owner, reminder_id: UUID) -> None:
    await mine.finish(ctx, owner, reminder_id)


@router.delete("/{reminder_id}", status_code=204)
async def remove(ctx: Context, owner: Owner, reminder_id: UUID) -> None:
    await mine.remove(ctx, owner, reminder_id)
