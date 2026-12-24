"""Shared by both sides of an ask: who is free when, and telling people things."""

import uuid
from collections.abc import Iterable
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agara.cal import client as calendar
from agara.matching import WeeklyHours, Window, expand_hours, fits, merge, subtract
from agara.models import Agent, CalendarAccount, Call, CallHours, Notification, User

HORIZON = timedelta(days=14)
LEAD = timedelta(minutes=15)  # never offer a call that starts sooner than this
DEFAULT_HOURS = [WeeklyHours(d, 9 * 60, 21 * 60) for d in range(7)]


class AskError(Exception):
    """Something the person can act on. The message is shown to them."""

    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


async def without_busy(db: AsyncSession, user_id: uuid.UUID, windows: Iterable[Window]) -> list[Window]:
    """Remove calls already booked and, if a calendar is connected, busy times."""
    windows = merge(windows)
    if not windows:
        return []
    start, end = windows[0].start, windows[-1].end
    calls = await db.scalars(
        select(Call).where(
            Call.owner_id == user_id, Call.starts_at < end, Call.starts_at > start - timedelta(hours=3)
        )
    )
    busy = [Window(c.starts_at, c.starts_at + timedelta(minutes=c.minutes)) for c in calls]
    account = await db.get(CalendarAccount, user_id)
    if account and not account.needs_reconnect:
        busy += await calendar.busy_times(user_id, start, end)
    return subtract(windows, busy)


async def availability(db: AsyncSession, user: User, start: datetime, end: datetime) -> list[Window]:
    """Call hours minus busy times."""
    rows = (await db.scalars(select(CallHours).where(CallHours.user_id == user.id))).all()
    hours = [WeeklyHours(r.weekday, r.start_minute, r.end_minute) for r in rows] or DEFAULT_HOURS
    return await without_busy(db, user.id, expand_hours(hours, user.timezone, start, end))


async def still_free(db: AsyncSession, user_id: uuid.UUID, start: datetime, minutes: int) -> bool:
    slot = Window(start, start + timedelta(minutes=minutes))
    return fits(start, minutes, await without_busy(db, user_id, [slot]))


def clip(windows: Iterable[Window], now: datetime) -> list[Window]:
    """Keep only what can still be booked."""
    first, last = now + LEAD, now + HORIZON
    return merge(Window(max(w.start, first), min(w.end, last)) for w in windows if w.end > first < last)


async def agent_of(db: AsyncSession, user_id: uuid.UUID) -> Agent:
    return (await db.scalars(select(Agent).where(Agent.user_id == user_id))).one()


def notify(db: AsyncSession, user_id: uuid.UUID, kind: str, text: str, ref: uuid.UUID | None = None) -> None:
    db.add(Notification(user_id=user_id, kind=kind, text=text, ref_id=ref))


def when(t: datetime, tz: str) -> str:
    local = t.astimezone(ZoneInfo(tz))
    return f"{local:%a} {local.day} {local:%b}, {local.hour % 12 or 12}:{local:%M} {local:%p}".replace(
        "AM", "am"
    ).replace("PM", "pm")
