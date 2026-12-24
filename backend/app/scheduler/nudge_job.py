"""
The 15-minute nudge job (SRS flow A, step 1).

Pure enough to test: run_for_user(user_id, now) returns a dict summarising
what the tick produced. It calls into calendar, reminders and nudges services
but has no scheduling side-effects itself.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from app.calendar.freebusy import get_calendar_client
from app.core.config import get_settings
from app.core.rhythm import PersonRhythm
from app.features.nudges import queries as nudge_queries
from app.features.nudges import service as nudges
from app.features.reminders import service as reminders
from app.scheduler.people_provider import get_people_provider


def _reason_for(person) -> str:
    """One line the frontend shows next to the person's name."""
    if person.last_talked is None:
        return f"you haven't spoken yet"
    days = (datetime.now(get_settings().tz) - person.last_talked).days
    return f"last spoke {days} days ago"


def run_for_user(user_id: str, now: datetime) -> dict[str, Any]:
    settings = get_settings()
    cal = get_calendar_client()
    # Peek a couple of hours ahead so "we're in a free slot" is a cheap check.
    fb = cal.get_free_slots(user_id, now, now + timedelta(hours=settings.scheduler_tick_minutes * 4 / 60))

    fired = reminders.fire_due_reminders(user_id, fb.slots, now)

    people = get_people_provider().for_user(user_id, now)
    # Enrich with last_nudged from the nudge store, so the per-person daily
    # cooldown holds across ticks even when the people provider itself is
    # stateless (as the mock is, and as Vaishnavi's query will be).
    enriched: list[PersonRhythm] = []
    for p in people:
        stored = nudge_queries.latest_nudged_date_for(user_id, p.person_id)
        # Store is the source of truth once nudges exist; otherwise we honour
        # whatever the provider already filled in.
        last_nudged = stored if stored is not None else p.last_nudged
        enriched.append(p.model_copy(update={"last_nudged": last_nudged}))
    pick = nudges.pick_one(enriched, fb.slots, now)

    nudge_id: str | None = None
    if pick is not None:
        nudge = nudges.create_nudge(user_id, pick, reason=_reason_for(pick), now=now)
        nudge_id = nudge.id

    return {
        "user_id": user_id,
        "now": now.isoformat(),
        "reminders_fired": fired,
        "nudge_id": nudge_id,
        "picked_person": pick.name if pick else None,
    }
