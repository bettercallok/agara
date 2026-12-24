"""Everything that happens because time passed. Safe to run more than one copy."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from agara.agent import asks, inbound
from agara.agent.common import notify
from agara.config import get_settings
from agara.db import sessionmaker
from agara.logs import setup_logging
from agara.models import OPEN_ASK, Ask, Call, InboundAsk, LoginSession, Nudge, Person, now
from agara.security import decrypt

log = logging.getLogger(__name__)

EVERY = 30  # seconds
BATCH = 100
IGNORED_AFTER = timedelta(days=3)


async def expire_asks(db: AsyncSession) -> None:
    rows = await db.scalars(
        select(Ask)
        .where(Ask.state.in_(OPEN_ASK), Ask.expires_at <= now())
        .limit(BATCH)
        .with_for_update(skip_locked=True)
    )
    for ask in rows:
        person = await db.get_one(Person, ask.person_id)
        ask.state, ask.proposal = "failed", None
        notify(
            db, ask.owner_id, "ask_failed", f"Your ask to {person.name} ran out without an answer.", ask.id
        )
    inbound_rows = await db.scalars(
        select(InboundAsk)
        .where(InboundAsk.state.in_(inbound.OPEN), InboundAsk.expires_at <= now())
        .limit(BATCH)
        .with_for_update(skip_locked=True)
    )
    for row in inbound_rows:
        row.state, row.payload = "failed", None
    await db.commit()


async def remind(db: AsyncSession) -> None:
    """One gentle reminder, halfway to expiry, and never a second."""
    wait = timedelta(hours=get_settings().reminder_after_hours)
    received = await db.scalars(
        select(InboundAsk)
        .where(
            InboundAsk.state == "input_required",
            InboundAsk.waiting_on == "person",
            InboundAsk.reminded_at.is_(None),
            InboundAsk.created_at <= now() - wait,
            ~InboundAsk.muted,
        )
        .limit(BATCH)
        .with_for_update(skip_locked=True)
    )
    for row in received:
        row.reminded_at = now()
        name = await inbound.sender_name(db, row)
        notify(db, row.owner_id, "ask_reminder", f"{name} is hoping to hear which time suits you.", row.id)
    # Without the app, the reminder has to come from the asker's own WhatsApp.
    links = await db.scalars(
        select(Ask)
        .where(
            Ask.channel == "link",
            Ask.state == "waiting",
            Ask.reminded_at.is_(None),
            Ask.created_at <= now() - wait,
        )
        .limit(BATCH)
        .with_for_update(skip_locked=True)
    )
    for ask in links:
        ask.reminded_at = now()
        person = await db.get_one(Person, ask.person_id)
        notify(
            db,
            ask.owner_id,
            "share_reminder",
            f"No answer from {person.name} yet. You can send the link once more.",
            ask.id,
        )
    await db.commit()


async def sync_asks(db: AsyncSession) -> None:
    """Ask the other agents where things stand, in case a push was lost."""
    ids = (
        await db.scalars(
            select(Ask.id)
            .where(
                Ask.channel == "agent",
                Ask.synced_at <= now() - timedelta(minutes=2),
                Ask.expires_at > now(),
                Ask.state.in_(OPEN_ASK),
            )
            .order_by(Ask.synced_at)
            .limit(BATCH)
        )
    ).all()
    await db.commit()
    for ask_id in ids:
        await asks.sync(db, ask_id, skip=True)


async def ask_outcomes(db: AsyncSession) -> None:
    calls = await db.scalars(
        select(Call)
        .where(
            Call.outcome_asked_at.is_(None),
            Call.talked.is_(None),
            Call.starts_at <= now() - timedelta(minutes=5),
        )
        .limit(BATCH)
        .with_for_update(skip_locked=True)
    )
    for call in calls:
        if call.starts_at + timedelta(minutes=call.minutes) > now():
            continue
        person = await db.get_one(Person, call.person_id)
        call.outcome_asked_at = now()
        notify(db, call.owner_id, "did_you_talk", f"Did you and {person.name} get to talk?", call.id)
    await db.commit()


async def show_nudges(db: AsyncSession) -> None:
    due = await db.scalars(
        select(Nudge)
        .join(Person, Person.id == Nudge.person_id)
        .where(Nudge.state == "pending", Nudge.due_at <= now(), ~Person.nudges_paused)
        .limit(BATCH)
        .with_for_update(skip_locked=True, of=Nudge)
    )
    for nudge in due:
        nudge.state, nudge.shown_at = "shown", now()
        notify(db, nudge.owner_id, "nudge", decrypt(nudge.text_enc), nudge.id)
    old = await db.scalars(
        select(Nudge)
        .where(Nudge.state == "shown", Nudge.shown_at <= now() - IGNORED_AFTER)
        .limit(BATCH)
        .with_for_update(skip_locked=True)
    )
    for nudge in old:
        nudge.state = "ignored"
    await db.flush()
    await _pause_after_two_ignored(db)
    await db.commit()


async def _pause_after_two_ignored(db: AsyncSession) -> None:
    """Two ignored nudges in a row about someone pause the rest."""
    people = (
        await db.scalars(
            select(Person)
            .join(Nudge, Nudge.person_id == Person.id)
            .where(Nudge.state == "ignored", ~Person.nudges_paused)
            .distinct()
            .limit(BATCH)
        )
    ).all()
    for person in people:
        last = (
            await db.scalars(
                select(Nudge.state)
                .where(
                    Nudge.person_id == person.id,
                    Nudge.state.in_(("ignored", "acted")),
                    Nudge.shown_at > (person.nudges_resumed_at or person.created_at),
                )
                .order_by(Nudge.shown_at.desc())
                .limit(2)
            )
        ).all()
        if list(last) == ["ignored", "ignored"]:
            person.nudges_paused = True


async def clean_up(db: AsyncSession) -> None:
    await db.execute(delete(LoginSession).where(LoginSession.expires_at <= now()))
    await db.commit()


JOBS: list[Callable[[AsyncSession], Awaitable[None]]] = [
    expire_asks,
    remind,
    sync_asks,
    ask_outcomes,
    show_nudges,
    clean_up,
]


async def run_once() -> None:
    for job in JOBS:
        try:
            async with sessionmaker()() as db:
                await job(db)
        except Exception:  # one failing job must not stop the others
            log.exception("job %s failed", job.__name__)


async def main() -> None:
    setup_logging()
    log.info("worker started")
    while True:
        await run_once()
        await asyncio.sleep(EVERY)


if __name__ == "__main__":
    asyncio.run(main())
