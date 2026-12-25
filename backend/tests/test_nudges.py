from datetime import datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.calendar.slots import FreeSlot
from app.core.auth import DEMO_USER_ID
from app.core.rhythm import PersonRhythm, Rhythm
from app.features.nudges import queries, service
from app.features.nudges.models import NudgeState
from app.main import app

TZ = ZoneInfo("Asia/Kolkata")


def _person(name, rhythm, last_talked=None, last_nudged=None):
    return PersonRhythm(
        person_id=uuid4(), name=name, rhythm=rhythm,
        last_talked=last_talked, last_nudged=last_nudged,
    )


def _slot(h1, h2):
    d = datetime(2026, 12, 25, h1, 0, tzinfo=TZ)
    e = datetime(2026, 12, 25, h2, 0, tzinfo=TZ)
    return FreeSlot(start=d, end=e)


@pytest.fixture(autouse=True)
def _clean():
    queries.clear()
    yield
    queries.clear()


def test_pick_one_returns_overdue_person_in_free_slot():
    now = datetime(2026, 12, 25, 10, 0, tzinfo=TZ)
    people = [
        _person("Mom", Rhythm.weekly, last_talked=now - timedelta(days=30)),
        _person("Dadi", Rhythm.weekly, last_talked=now - timedelta(days=2)),
    ]
    pick = service.pick_one(people, [_slot(9, 13)], now)
    assert pick is not None and pick.name == "Mom"


def test_pick_one_returns_none_in_quiet_hours():
    now = datetime(2026, 12, 25, 23, 0, tzinfo=TZ)
    people = [_person("Mom", Rhythm.weekly)]
    assert service.pick_one(people, [_slot(21, 23)], now) is None


def test_pick_one_returns_none_when_busy():
    now = datetime(2026, 12, 25, 14, 0, tzinfo=TZ)
    people = [_person("Mom", Rhythm.weekly)]
    assert service.pick_one(people, [_slot(9, 13)], now) is None


def test_pick_one_respects_daily_cooldown():
    now = datetime(2026, 12, 25, 10, 0, tzinfo=TZ)
    people = [
        _person(
            "Mom", Rhythm.weekly,
            last_talked=now - timedelta(days=30),
            last_nudged=now - timedelta(hours=2),
        ),
    ]
    assert service.pick_one(people, [_slot(9, 13)], now) is None


def test_create_nudge_persists_and_api_returns_it():
    now = datetime(2026, 12, 25, 10, 0, tzinfo=TZ)
    p = _person("Mom", Rhythm.weekly, last_talked=now - timedelta(days=30))
    n = service.create_nudge(DEMO_USER_ID, p, reason="weekly check-in due", now=now)
    assert n.state == NudgeState.pending

    client = TestClient(app)
    r = client.get(f"/v1/nudges/{n.id}")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["person_name"] == "Mom"
    assert body["state"] == NudgeState.opened.value  # GET marks it opened

    r = client.get("/v1/nudges")
    assert r.status_code == 200
    assert len(r.json()) == 1


def test_api_404_for_unknown_or_other_users_nudge():
    now = datetime(2026, 12, 25, 10, 0, tzinfo=TZ)
    p = _person("Mom", Rhythm.weekly, last_talked=now - timedelta(days=30))
    someone_else = UUID("00000000-0000-0000-0000-000000000099")
    n = service.create_nudge(someone_else, p, "x", now)
    client = TestClient(app)
    assert client.get(f"/v1/nudges/{n.id}").status_code == 404
    assert client.get(f"/v1/nudges/{uuid4()}").status_code == 404
