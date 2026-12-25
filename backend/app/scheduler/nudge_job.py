"""
The 15-minute nudge job (SRS flow A, step 1).

Pure enough to test: run_for_user(user_id, now) returns a dict summarising
what the tick produced. It calls into calendar, reminders and nudges services
but has no scheduling side-effects itself.

After the 26 Dec plan shift, the created Nudge is intended to surface in the
user's chat as a CallCard via Om's `tell(ctx, user_id, CallCard(...), nudge.id,
"nudged")`. That wiring plugs in once `voice/context.py` is on this branch.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from app.calendar.freebusy import get_calendar_client
from app.core.config import get_settings
from app.core.rhythm import PersonRhythm
from app.features.nudges import queries as nudge_queries
from app.features.nudges import service as nudges
from app.features.reminders import service as reminders
from app.scheduler.people_provider import get_people_provider


def _reason_for(person: PersonRhythm, now: datetime) -> str:
    """One line the chat card will show. Never counts the days (per the plan)."""
    if person.last_talked is None:
        return "you haven't spoken yet"
    gap = now - person.last_talked
    if gap > timedelta(weeks=4):
        return "it's been a while"
    if gap > timedelta(days=10):
        return "about time to catch up"
    return "a good moment to call"


def run_for_user(user_id: UUID, now: datetime) -> dict[str, Any]:
    settings = get_settings()
    cal = get_calendar_client()
    fb = cal.get_free_slots(
        user_id,
        now,
        now + timedelta(hours=settings.scheduler_tick_minutes * 4 / 60),
    )

    fired = reminders.fire_due_reminders(user_id, fb.slots, now)

    people = get_people_provider().for_user(user_id, now)
    enriched: list[PersonRhythm] = []
    for p in people:
        stored = nudge_queries.latest_nudged_date_for(user_id, p.person_id)
        last_nudged = stored if stored is not None else p.last_nudged
        enriched.append(p.model_copy(update={"last_nudged": last_nudged}))
    pick = nudges.pick_one(enriched, fb.slots, now)

    nudge_id: UUID | None = None
    if pick is not None:
        nudge = nudges.create_nudge(user_id, pick, reason=_reason_for(pick, now), now=now)
        nudge_id = nudge.id

    return {
        "user_id": str(user_id),
        "now": now.isoformat(),
        "reminders_fired": [str(x) for x in fired],
        "nudge_id": str(nudge_id) if nudge_id else None,
        "picked_person": pick.name if pick else None,
    }
