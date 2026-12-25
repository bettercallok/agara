import asyncio

import pytest
from fastapi.testclient import TestClient

from app.voice.demo_data import add_demo_data
from app.voice.dev import create_app

from ..conftest import OM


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
        assert [p["nickname"] for p in client.get("/v1/people").json()] == ["Dadi", "Ajji", "Riya"]
        assert len(client.get("/v1/thoughts").json()) == 4


def test_the_demo_app_refuses_to_run_in_production(context):
    with pytest.raises(RuntimeError):
        create_app(context.settings.model_copy(update={"app_env": "production"}))
