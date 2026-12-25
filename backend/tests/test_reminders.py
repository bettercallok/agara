from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.calendar.slots import FreeSlot
from app.core.auth import DEMO_USER_ID
from app.features.actions import queries as actions_queries
from app.features.actions import service as actions_service
from app.features.actions.models import ActionState
from app.features.nudges import queries as nudge_queries
from app.features.reminders import queries, service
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
    r = client.post("/v1/reminders", json={
        "person_id": str(uuid4()), "person_name": "Dadi",
        "condition": "next_free",
    })
    assert r.status_code == 200, r.text
    body = r.json()
    # action_id is a valid UUID string now
    assert len(body["action_id"]) == 36
    assert "Dadi" in body["confirm_text"]


def test_confirming_action_persists_the_reminder():
    client = TestClient(app)
    r = client.post("/v1/reminders", json={
        "person_id": str(uuid4()), "person_name": "Dadi", "condition": "next_free",
    })
    aid = r.json()["action_id"]
    r = client.post(f"/v1/actions/{aid}/confirm")
    assert r.status_code == 200
    assert r.json()["state"] == ActionState.confirmed.value

    reminders = list(queries.pending_for_owner(DEMO_USER_ID))
    assert len(reminders) == 1
    assert reminders[0].person_name == "Dadi"


def test_fire_in_next_free_slot_creates_nudge():
    now = datetime(2026, 12, 25, 10, 0, tzinfo=TZ)
    actions_service.propose_action(DEMO_USER_ID, service.TOOL, {
        "person_id": str(uuid4()), "person_name": "Dadi",
        "condition": "next_free", "at": None,
    })
    aid = next(iter(actions_queries.all_for_owner(DEMO_USER_ID))).id
    actions_service.confirm_action(DEMO_USER_ID, aid)

    fired = service.fire_due_reminders(DEMO_USER_ID, [_slot(9, 13)], now)
    assert len(fired) == 1
    fired2 = service.fire_due_reminders(DEMO_USER_ID, [_slot(9, 13)], now + timedelta(minutes=15))
    assert fired2 == []


def test_at_time_fires_when_time_has_passed():
    now = datetime(2026, 12, 25, 10, 0, tzinfo=TZ)
    actions_service.propose_action(DEMO_USER_ID, service.TOOL, {
        "person_id": str(uuid4()), "person_name": "Dadi",
        "condition": "at_time", "at": (now - timedelta(minutes=5)).isoformat(),
    })
    aid = next(iter(actions_queries.all_for_owner(DEMO_USER_ID))).id
    actions_service.confirm_action(DEMO_USER_ID, aid)

    fired = service.fire_due_reminders(DEMO_USER_ID, [_slot(9, 13)], now)
    assert len(fired) == 1
