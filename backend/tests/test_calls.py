from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.core.auth import DEMO_USER_ID
from app.core.rhythm import PersonRhythm, Rhythm
from app.features.calls import queries, service
from app.features.calls.models import CallChannel
from app.features.nudges import queries as nudge_queries
from app.features.nudges.models import NudgeState
from app.features.nudges.service import create_nudge
from app.main import app

TZ = ZoneInfo("Asia/Kolkata")


@pytest.fixture(autouse=True)
def _clean():
    queries.clear()
    nudge_queries.clear()
    yield
    queries.clear()
    nudge_queries.clear()


def test_build_phone_link_strips_formatting():
    link = service.build_link(CallChannel.phone, "+91 98 765 43210")
    assert link == "tel:+919876543210"


def test_build_whatsapp_link_includes_text():
    link = service.build_link(CallChannel.whatsapp, "+919876543210", "I'm free till 9")
    assert link.startswith("https://wa.me/919876543210?text=")
    assert "till" in link  # url-encoded intact


def test_start_call_creates_log_and_returns_link():
    client = TestClient(app)
    r = client.post("/v1/calls", json={
        "person_id": str(uuid4()), "person_name": "Mom",
        "channel": "phone", "phone": "+919876543210",
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["link"] == "tel:+919876543210"
    from uuid import UUID as _UUID
    assert queries.get(_UUID(body["call_id"])) is not None


def test_patch_call_records_talked_yes():
    client = TestClient(app)
    r = client.post("/v1/calls", json={
        "person_id": str(uuid4()), "person_name": "Mom",
        "channel": "phone", "phone": "+919876543210",
    })
    call_id = r.json()["call_id"]
    r = client.patch(f"/v1/calls/{call_id}", json={"talked": True})
    assert r.status_code == 200
    assert r.json()["talked"] is True


def test_starting_call_from_nudge_marks_it_acted():
    now = datetime(2026, 12, 25, 10, 0, tzinfo=TZ)
    p_mom = uuid4()
    p = PersonRhythm(person_id=p_mom, name="Mom", rhythm=Rhythm.weekly)
    n = create_nudge(DEMO_USER_ID, p, "weekly check-in", now)
    client = TestClient(app)
    r = client.post("/v1/calls", json={
        "person_id": str(p_mom), "person_name": "Mom",
        "channel": "phone", "phone": "+919876543210",
        "nudge_id": str(n.id),
    })
    assert r.status_code == 200
    assert nudge_queries.get(n.id).state == NudgeState.acted
