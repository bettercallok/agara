from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.core.rhythm import PersonRhythm, Rhythm
from app.features.nudges import queries as nudge_queries
from app.features.reminders import queries as reminder_queries
from app.scheduler.nudge_job import run_for_user
from app.scheduler.people_provider import MockPeopleProvider, set_people_provider

TZ = ZoneInfo("Asia/Kolkata")


@pytest.fixture(autouse=True)
def _clean():
    nudge_queries.clear()
    reminder_queries.clear()
    set_people_provider(MockPeopleProvider())
    yield
    nudge_queries.clear()
    reminder_queries.clear()


def test_tick_during_free_slot_creates_a_nudge():
    now = datetime(2026, 12, 25, 10, 0, tzinfo=TZ)  # free in mock (9-13)
    result = run_for_user("u_demo", now)
    assert result["nudge_id"] is not None
    assert result["picked_person"] in {"Mom", "Dadi", "Riya"}


def test_tick_during_quiet_hours_does_nothing():
    now = datetime(2026, 12, 25, 23, 30, tzinfo=TZ)  # quiet
    result = run_for_user("u_demo", now)
    assert result["nudge_id"] is None


def test_tick_outside_free_slot_does_nothing():
    now = datetime(2026, 12, 25, 13, 30, tzinfo=TZ)  # 1pm-2:30 is busy in mock
    result = run_for_user("u_demo", now)
    assert result["nudge_id"] is None


def test_two_ticks_same_day_only_one_nudge_per_person():
    now = datetime(2026, 12, 25, 10, 0, tzinfo=TZ)

    class SinglePerson:
        def for_user(self, user_id, now):
            return [
                PersonRhythm(
                    person_id="p_only",
                    name="Only",
                    rhythm=Rhythm.daily,
                    last_talked=now - timedelta(days=30),
                    last_nudged=now,  # already nudged today
                )
            ]

    set_people_provider(SinglePerson())
    result = run_for_user("u_demo", now + timedelta(minutes=30))
    assert result["nudge_id"] is None
