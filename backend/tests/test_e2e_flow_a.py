"""
End-to-end: SRS flow A (call nudge) via the scheduler path.

After the 26 Dec plan shift, the "remind me" chat entry point lives in Om's
`features/chat` + `agent/understand`. This file only exercises Gauravi's
scheduler/call path.
"""
from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.core.auth import DEMO_USER_ID
from app.features.actions import queries as actions_q
from app.features.calls import queries as calls_q
from app.features.nudges import queries as nudges_q
from app.features.reminders import queries as reminders_q
from app.main import app
from app.scheduler.nudge_job import run_for_user
from app.scheduler.people_provider import P_MOM, MockPeopleProvider, set_people_provider

TZ = ZoneInfo("Asia/Kolkata")


@pytest.fixture(autouse=True)
def _clean():
    for q in (actions_q, nudges_q, calls_q, reminders_q):
        q.clear()
    set_people_provider(MockPeopleProvider())
    yield
    for q in (actions_q, nudges_q, calls_q, reminders_q):
        q.clear()


def test_full_flow_scheduler_creates_nudge_then_call_then_record():
    client = TestClient(app)

    tick_now = datetime(2026, 12, 25, 10, 0, tzinfo=TZ)
    result = run_for_user(DEMO_USER_ID, tick_now)
    assert result["nudge_id"] is not None
    assert result["picked_person"] in {"Mom", "Dadi", "Riya"}

    nudge_id = result["nudge_id"]
    r = client.get(f"/v1/nudges/{nudge_id}")
    assert r.status_code == 200
    assert r.json()["state"] == "opened"

    r = client.post(
        "/v1/calls",
        json={
            "person_id": str(P_MOM),
            "person_name": result["picked_person"],
            "channel": "phone",
            "phone": "+919876543210",
            "nudge_id": nudge_id,
        },
    )
    assert r.status_code == 200
    call_id = r.json()["call_id"]

    assert nudges_q.get(UUID(nudge_id)).state == "acted"

    r = client.patch(f"/v1/calls/{call_id}", json={"talked": True})
    assert r.status_code == 200
    assert r.json()["talked"] is True


def test_scheduler_runs_hourly_sequence_without_double_nudging():
    set_people_provider(MockPeopleProvider())
    base = datetime(2026, 12, 25, 9, 0, tzinfo=TZ)
    picks = []
    for i in range(4):
        tick = base + timedelta(hours=i)
        result = run_for_user(DEMO_USER_ID, tick)
        if result["picked_person"]:
            picks.append(result["picked_person"])
    assert len(picks) == len(set(picks))
