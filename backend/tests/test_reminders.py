from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.calendar.slots import FreeSlot
from app.features.actions import queries as actions_queries
from app.features.actions import service as actions_service
from app.features.actions.models import ActionState
from app.features.nudges import queries as nudge_queries
from app.features.reminders import queries, service
from app.features.reminders.models import ReminderCondition, ReminderState
from app.main import app

TZ = ZoneInfo("Asia/Kolkata")


def _slot(h1, h2):
    d = datetime(2026, 12, 25, h1, 0, tzinfo=TZ)
    return FreeSlot(start=d, end=datetime(2026, 12, 25, h2, 0, tzinfo=TZ))


@pytest.fixture(autouse=True)
def _clean():
    queries.clear()
    nudge_queries.clear()
    actions_queries.clear()
    yield
    queries.clear()
    nudge_queries.clear()
    actions_queries.clear()


def test_api_create_returns_action_and_card_text():
    client = TestClient(app)
    r = client.post("/reminders", json={
        "person_id": "p_dadi", "person_name": "Dadi",
        "condition": "next_free",
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["action_id"].startswith("a_")
    assert "Dadi" in body["confirm_text"]


def test_confirming_action_persists_the_reminder():
    client = TestClient(app)
    r = client.post("/reminders", json={
        "person_id": "p_dadi", "person_name": "Dadi", "condition": "next_free",
    })
    aid = r.json()["action_id"]
    r = client.post(f"/actions/{aid}/confirm")
    assert r.status_code == 200
    assert r.json()["state"] == ActionState.confirmed.value

    # reminder exists in pending state
    reminders = list(queries.pending_for_owner("u_demo"))
    assert len(reminders) == 1
    assert reminders[0].person_name == "Dadi"


def test_fire_in_next_free_slot_creates_nudge():
    # create reminder via service bypass (don't test the confirm path twice)
    now = datetime(2026, 12, 25, 10, 0, tzinfo=TZ)
    actions_service.propose_action("u_demo", service.TOOL, {
        "person_id": "p_dadi", "person_name": "Dadi",
        "condition": "next_free", "at": None,
    })
    # confirm so reminder lands in store
    aid = next(iter(actions_queries.all_for_owner("u_demo"))).id
    actions_service.confirm_action("u_demo", aid)

    fired = service.fire_due_reminders("u_demo", [_slot(9, 13)], now)
    assert len(fired) == 1
    # subsequent tick within same slot does not refire
    fired2 = service.fire_due_reminders("u_demo", [_slot(9, 13)], now + timedelta(minutes=15))
    assert fired2 == []


def test_at_time_fires_when_time_has_passed():
    now = datetime(2026, 12, 25, 10, 0, tzinfo=TZ)
    actions_service.propose_action("u_demo", service.TOOL, {
        "person_id": "p_dadi", "person_name": "Dadi",
        "condition": "at_time", "at": (now - timedelta(minutes=5)).isoformat(),
    })
    aid = next(iter(actions_queries.all_for_owner("u_demo"))).id
    actions_service.confirm_action("u_demo", aid)

    fired = service.fire_due_reminders("u_demo", [_slot(9, 13)], now)
    assert len(fired) == 1
