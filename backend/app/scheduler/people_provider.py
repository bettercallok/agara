"""
People-rhythm provider.

TODO(vaishnavi): replace the mock with a query against the `people` table
(section 9 of the SRS) keyed to owner_id. The nudge job only cares about the
PersonRhythm fields — person_id, name, rhythm, last_talked, last_nudged.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Protocol

from app.core.rhythm import PersonRhythm, Rhythm


class PeopleProvider(Protocol):
    def for_user(self, user_id: str, now: datetime) -> list[PersonRhythm]: ...


class MockPeopleProvider:
    """Three demo people with different overdue levels."""

    def for_user(self, user_id: str, now: datetime) -> list[PersonRhythm]:
        return [
            PersonRhythm(
                person_id="p_mom",
                name="Mom",
                rhythm=Rhythm.weekly,
                last_talked=now - timedelta(days=12),
            ),
            PersonRhythm(
                person_id="p_dadi",
                name="Dadi",
                rhythm=Rhythm.weekly,
                last_talked=now - timedelta(days=5),
            ),
            PersonRhythm(
                person_id="p_riya",
                name="Riya",
                rhythm=Rhythm.fortnightly,
                last_talked=now - timedelta(days=20),
            ),
        ]


_PROVIDER: PeopleProvider = MockPeopleProvider()


def get_people_provider() -> PeopleProvider:
    return _PROVIDER


def set_people_provider(p: PeopleProvider) -> None:
    """For tests and for Vaishnavi's integration pass."""
    global _PROVIDER
    _PROVIDER = p
