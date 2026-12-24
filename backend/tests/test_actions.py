from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.features.actions import queries, service
from app.features.actions.models import ActionState
from app.main import app

# Note: executors are module-registered by each feature at import time.
# We do NOT clear them between tests — clearing would unregister reminders /
# nudges / calls executors that other tests depend on. Tests here use tool
# names ("_test.*") that no feature registers.


@pytest.fixture(autouse=True)
def _clean():
    queries.clear()
    yield
    queries.clear()


def test_propose_and_get():
    aid = service.propose_action(
        owner_id="u1", tool="_test.echo", arguments={"x": 1}, confirm_text="?"
    )
    a = service.get_action("u1", aid)
    assert a.tool == "_test.echo"
    assert a.state == ActionState.proposed


def test_other_user_cannot_see_action():
    from app.core.errors import NotAllowed

    aid = service.propose_action(owner_id="u1", tool="_test.echo", arguments={})
    with pytest.raises(NotAllowed):
        service.get_action("u2", aid)


def test_confirm_runs_executor_and_marks_confirmed():
    seen: dict = {}

    def echo(owner_id, args):
        seen.update(args)
        return {"ok": True, "owner": owner_id}

    service.register_executor("_test.echo", echo)
    aid = service.propose_action(owner_id="u1", tool="_test.echo", arguments={"x": 42})

    a = service.confirm_action("u1", aid)
    assert a.state == ActionState.confirmed
    assert a.result == {"ok": True, "owner": "u1"}
    assert seen == {"x": 42}


def test_confirm_without_executor_rejects():
    from app.core.errors import ToolRejected

    aid = service.propose_action(owner_id="u1", tool="_test.unregistered", arguments={})
    with pytest.raises(ToolRejected):
        service.confirm_action("u1", aid)


def test_confirm_expired_marks_expired():
    service.register_executor("_test.echo2", lambda o, a: {})
    aid = service.propose_action(
        owner_id="u1", tool="_test.echo2", arguments={}, ttl=timedelta(seconds=-1)
    )
    a = service.confirm_action("u1", aid)
    assert a.state == ActionState.expired


def test_api_confirm_and_reject_roundtrip():
    service.register_executor("_test.echo3", lambda o, a: {"ok": True})
    aid = service.propose_action(owner_id="u_demo", tool="_test.echo3", arguments={})
    client = TestClient(app)
    r = client.post(f"/actions/{aid}/confirm")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["state"] == "confirmed"
    assert body["result"] == {"ok": True}
