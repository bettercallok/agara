"""
People-rhythm provider.

TODO(vaishnavi): replace the mock with a query against the `people` table.
Returns `PersonRhythm` objects; the scheduler enriches `last_nudged` from
the nudge store.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID

from app.core.rhythm import PersonRhythm, Rhythm

# Deterministic UUIDs for the three demo people.
P_MOM = UUID("00000000-0000-0000-0000-00000000000a")
P_DADI = UUID("00000000-0000-0000-0000-00000000000b")
P_RIYA = UUID("00000000-0000-0000-0000-00000000000c")


class PeopleProvider(Protocol):
    def for_user(self, user_id: UUID, now: datetime) -> list[PersonRhythm]: ...


class MockPeopleProvider:
    def for_user(self, user_id: UUID, now: datetime) -> list[PersonRhythm]:
        # Normalise to tz-aware UTC so arithmetic with tz-aware `now` works.
        if now.tzinfo is None:
            now = now.replace(tzinfo=UTC)
        return [
            PersonRhythm(
                person_id=P_MOM, name="Mom",
                rhythm=Rhythm.weekly, last_talked=now - timedelta(days=12),
            ),
            PersonRhythm(
                person_id=P_DADI, name="Dadi",
                rhythm=Rhythm.weekly, last_talked=now - timedelta(days=5),
            ),
            PersonRhythm(
                person_id=P_RIYA, name="Riya",
                rhythm=Rhythm.fortnightly, last_talked=now - timedelta(days=20),
            ),
        ]


_PROVIDER: PeopleProvider = MockPeopleProvider()


def get_people_provider() -> PeopleProvider:
    return _PROVIDER


def set_people_provider(p: PeopleProvider) -> None:
    global _PROVIDER
    _PROVIDER = p
