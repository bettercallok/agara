"""
End-to-end: SRS flow A (call nudge) + flow B (remind me).

Walks the whole pipeline:
  1. user asks the agent to remind them to call Dadi when free
  2. user confirms the proposed action
  3. the scheduler tick fires in a free slot -> a nudge is created
  4. the user opens the nudge, starts a call
  5. records "yes we talked"
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.features.actions import queries as actions_q
from app.features.calls import queries as calls_q
from app.features.nudges import queries as nudges_q
from app.features.reminders import queries as reminders_q
from app.main import app
from app.scheduler.nudge_job import run_for_user
from app.scheduler.people_provider import MockPeopleProvider, set_people_provider

TZ = ZoneInfo("Asia/Kolkata")


@pytest.fixture(autouse=True)
def _clean():
    for q in (actions_q, nudges_q, calls_q, reminders_q):
        q.clear()
    set_people_provider(MockPeopleProvider())
    yield
    for q in (actions_q, nudges_q, calls_q, reminders_q):
        q.clear()


def test_full_flow_remind_then_nudge_then_call():
    client = TestClient(app)

    # 1. User talks to the agent.
    r = client.post("/agent/chat", json={"text": "remind me to call Dadi when I'm free"})
    assert r.status_code == 200, r.text
    action_id = r.json()["card"]["action_id"]

    # 2. User confirms the proposed reminder.
    r = client.post(f"/actions/{action_id}/confirm")
    assert r.status_code == 200
    assert r.json()["state"] == "confirmed"
    pending = list(reminders_q.pending_for_owner("u_demo"))
    assert len(pending) == 1
    assert pending[0].person_name == "Dadi"

    # 3. Scheduler tick in a free slot.
    tick_now = datetime(2026, 12, 25, 10, 0, tzinfo=TZ)
    result = run_for_user("u_demo", tick_now)
    # Both a reminder-fired nudge and the daily pick could land; we care
    # that Dadi's reminder fired and produced a nudge.
    assert len(result["reminders_fired"]) == 1
    assert len(list(nudges_q.latest_for_owner("u_demo"))) >= 1

    nudge = next(
        n for n in nudges_q.latest_for_owner("u_demo") if n.person_name == "Dadi"
    )

    # 4. User opens the nudge screen and starts a call.
    r = client.get(f"/nudges/{nudge.id}")
    assert r.status_code == 200
    assert r.json()["state"] == "opened"

    r = client.post("/calls", json={
        "person_id": nudge.person_id,
        "person_name": nudge.person_name,
        "channel": "phone",
        "phone": "+919876543210",
        "nudge_id": nudge.id,
    })
    assert r.status_code == 200
    call_id = r.json()["call_id"]

    # Starting the call marks the nudge as acted.
    assert nudges_q.get(nudge.id).state == "acted"

    # 5. User records "yes we talked".
    r = client.patch(f"/calls/{call_id}", json={"talked": True})
    assert r.status_code == 200
    assert r.json()["talked"] is True


def test_rejecting_reminder_card_does_not_create_a_reminder():
    client = TestClient(app)
    r = client.post("/agent/chat", json={"text": "remind me to call Mom when I'm free"})
    action_id = r.json()["card"]["action_id"]

    r = client.post(f"/actions/{action_id}/reject")
    assert r.status_code == 200
    assert r.json()["state"] == "rejected"
    assert list(reminders_q.pending_for_owner("u_demo")) == []


def test_scheduler_runs_hourly_sequence_without_double_nudging():
    """
    Simulate four ticks across the morning. The rhythm cooldown should mean
    at most one new nudge per person per day, even though multiple people
    are overdue.
    """
    set_people_provider(MockPeopleProvider())  # three demo people
    base = datetime(2026, 12, 25, 9, 0, tzinfo=TZ)
    picks = []
    for i in range(4):
        tick = base + timedelta(hours=i)
        result = run_for_user("u_demo", tick)
        if result["picked_person"]:
            picks.append(result["picked_person"])
    # None of the picks should repeat.
    assert len(picks) == len(set(picks))
