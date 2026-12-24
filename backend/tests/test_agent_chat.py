import pytest
from fastapi.testclient import TestClient

from app.features.actions import queries as actions_queries
from app.features.reminders import queries as reminder_queries
from app.main import app


@pytest.fixture(autouse=True)
def _clean():
    reminder_queries.clear()
    actions_queries.clear()
    yield
    reminder_queries.clear()
    actions_queries.clear()


def test_remind_me_phrase_proposes_a_reminder_card():
    client = TestClient(app)
    r = client.post("/agent/chat", json={"text": "remind me to call Dadi when I'm free"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["card"] is not None
    assert "Dadi" in body["card"]["confirm_text"]
    assert body["card"]["action_id"].startswith("a_")


def test_unknown_phrase_returns_fallback_without_card():
    client = TestClient(app)
    r = client.post("/agent/chat", json={"text": "what's the weather"})
    assert r.status_code == 200
    body = r.json()
    assert body["card"] is None
    assert body["reply"]


def test_confirming_the_proposed_card_creates_the_reminder():
    client = TestClient(app)
    r = client.post("/agent/chat", json={"text": "remind me to call Mom when I'm free"})
    aid = r.json()["card"]["action_id"]
    r = client.post(f"/actions/{aid}/confirm")
    assert r.status_code == 200
    assert r.json()["state"] == "confirmed"
    assert len(list(reminder_queries.pending_for_owner("u_demo"))) == 1
