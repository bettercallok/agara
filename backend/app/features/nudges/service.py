"""
Nudge selection and recording.

pick_one(): given the user's free windows + their people + "now", picks at most
one nudgeable person (SRS flow A, step 2). Pure function — fed by the scheduler.

After the 26 Dec plan shift, the created Nudge is also surfaced into the user's
chat as a CallCard via `tell(ctx, user_id, CallCard(...), nudge.id, "nudged")`.
That `tell` call lives in the scheduler's nudge job, not here, because this
module stays dependency-free for unit tests.
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from app.calendar.slots import FreeSlot
from app.core.config import get_settings
from app.core.matching import contains_now
from app.core.rhythm import PersonRhythm, is_due, nudge_cooldown_ok, priority
from app.core.time_utils import is_quiet
from app.features.nudges import queries
from app.features.nudges.models import Nudge, NudgeState


def pick_one(
    people: list[PersonRhythm],
    free_slots: list[FreeSlot],
    now: datetime,
) -> PersonRhythm | None:
    """One person who is due, outside quiet hours, with at most one unasked
    nudge a day, inside a free calendar slot."""
    settings = get_settings()
    if is_quiet(now, settings.quiet_hours_start, settings.quiet_hours_end):
        return None
    if contains_now(free_slots, now) is None:
        return None

    candidates = [
        p for p in people
        if is_due(p, now) and nudge_cooldown_ok(p, now, settings.daily_nudge_limit)
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda p: (priority(p, now), p.name), reverse=True)
    return candidates[0]


def create_nudge(
    owner_id: UUID, person: PersonRhythm, reason: str, now: datetime
) -> Nudge:
    nudge = Nudge(
        owner_id=owner_id,
        person_id=person.person_id,
        person_name=person.name,
        reason=reason,
        created_at=now,
    )
    queries.put(nudge)
    return nudge


def mark_opened(owner_id: UUID, nudge_id: UUID) -> Nudge | None:
    n = queries.get(nudge_id)
    if n is None or n.owner_id != owner_id:
        return None
    return queries.set_state(nudge_id, NudgeState.opened)


def mark_acted(owner_id: UUID, nudge_id: UUID) -> Nudge | None:
    n = queries.get(nudge_id)
    if n is None or n.owner_id != owner_id:
        return None
    return queries.set_state(nudge_id, NudgeState.acted)
