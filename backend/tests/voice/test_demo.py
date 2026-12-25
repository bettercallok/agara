import asyncio

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.voice.demo_data import add_demo_data
from app.voice.dev import DEMO_CIRCLE, create_app

from ..conftest import OM, send


def test_demo_data_fills_the_screen_once(context):
    context.speech = None
    for _ in range(2):
        asyncio.run(add_demo_data(context, OM))
    # This circle has only Dadi, so Riya's lines are left out.
    reply, sent = asyncio.run(context.thoughts.list(OM))
    assert (sent.from_side, reply.from_side, reply.reply_to) == ("me", "them", sent.id)
    assert "दाल" in sent.translation and reply.translation.startswith("Next time")


def test_demo_data_uses_the_real_pipeline_when_there_is_a_key(context, speech):
    asyncio.run(add_demo_data(context, OM))
    assert speech.steps.count("speak") == 2


def test_the_demo_app_starts_filled(context):
    settings = context.settings.model_copy(update={"demo_data": True})
    with TestClient(create_app(settings)) as client:
        circle = [p["nickname"] for p in client.get("/v1/people").json()]
        assert circle == ["Dadi", "Ajji", "Riya", "Nana"]
        as_riya = client.get("/v1/people", headers={"x-demo-user": "riya"}).json()
        assert [p["nickname"] for p in as_riya] == ["Om"]
        assert len(client.get("/v1/thoughts").json()) == 4


def test_the_demo_app_refuses_to_run_in_production(context):
    with pytest.raises(RuntimeError):
        create_app(context.settings.model_copy(update={"app_env": "production"}))


def test_thoughts_and_links_survive_a_restart(context, database_url):
    settings = context.settings.model_copy(update={"database_url": SecretStr(database_url)})
    with TestClient(create_app(settings)) as before:
        sent = send(before, "text", None, person=DEMO_CIRCLE[0], words="I reached home").json()
        link = before.post(f"/v1/thoughts/{sent['id']}/link").json()["url"]

    with TestClient(create_app(settings)) as after:
        assert after.get("/v1/thoughts").json()[0]["words"] == "I reached home"
        assert after.get(f"/v1/guest/{link.split('/g/')[1]}").json()["words"] == "I reached home"


def test_the_demo_app_says_when_the_database_is_behind(context, empty_database_url):
    settings = context.settings.model_copy(update={"database_url": SecretStr(empty_database_url)})
    with pytest.raises(RuntimeError, match="app.db.migrate"):
        create_app(settings)
