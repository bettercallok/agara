"""
"Is this person due for a nudge?" logic.

Each person has a rhythm (daily / weekly / fortnightly / monthly). A person
is due when enough time has elapsed since last_talked. The picker in the
scheduler picks ONE due person per tick.
"""
from datetime import datetime, timedelta
from enum import Enum

from pydantic import BaseModel


class Rhythm(str, Enum):
    daily = "daily"
    weekly = "weekly"
    fortnightly = "fortnightly"
    monthly = "monthly"


RHYTHM_DAYS: dict[Rhythm, int] = {
    Rhythm.daily: 1,
    Rhythm.weekly: 7,
    Rhythm.fortnightly: 14,
    Rhythm.monthly: 30,
}


class PersonRhythm(BaseModel):
    person_id: str
    name: str
    rhythm: Rhythm
    last_talked: datetime | None = None
    last_nudged: datetime | None = None


def is_due(person: PersonRhythm, now: datetime) -> bool:
    gap = timedelta(days=RHYTHM_DAYS[person.rhythm])
    if person.last_talked is None:
        return True
    return (now - person.last_talked) >= gap


def nudge_cooldown_ok(person: PersonRhythm, now: datetime, max_per_day: int = 1) -> bool:
    """At most `max_per_day` unasked nudges for this person today."""
    if person.last_nudged is None:
        return True
    # Same local-day check.
    return person.last_nudged.date() != now.date()


def priority(person: PersonRhythm, now: datetime) -> float:
    """How overdue; higher = pick first. Ties broken by name later."""
    if person.last_talked is None:
        return float("inf")
    gap = timedelta(days=RHYTHM_DAYS[person.rhythm])
    elapsed = now - person.last_talked
    return elapsed / gap
