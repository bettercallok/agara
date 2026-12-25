from uuid import UUID, uuid4

import pytest

from app.voice.context import Person

from ..conftest import DADI, OM, RIYA, WEBM

RIYA_FRIEND = Person(UUID(int=13), "Riya", "en-IN", user_id=RIYA)
NANA = Person(UUID(int=14), "Nana", "hi-IN", has_whatsapp=False, phone="+91 98765 43210")
OM_FRIEND = Person(UUID(int=21), "Omi", "en-IN", user_id=OM)


@pytest.fixture(autouse=True)
def circles(context):
    """Om and Riya both have the app and are linked. Dadi has WhatsApp, and Nana a basic phone."""
    context.directory.circles = {OM: [DADI, RIYA_FRIEND, NANA], RIYA: [OM_FRIEND]}
    return context.directory.circles


@pytest.fixture
def say(reader):
    """Says something in the chat. `filled` is what the AI makes of it."""

    def _say(client, words="Riya se baat karni hai", person="Riya", voice=None, **filled):
        reader.filled = {"name_said": person, "person": person or "nobody"} | filled
        fields = {"client_id": str(uuid4())}
        if voice:
            return client.post(
                "/v1/chat/messages",
                data=fields | {"duration_ms": "4000"},
                files={"file": ("note", WEBM)},
            )
        return client.post("/v1/chat/messages", data=fields | {"words": words})

    return _say


@pytest.fixture
def plan(say):
    """The agent's answer to a request."""
    return lambda client, *args, **fields: say(client, *args, **fields).json()[1]


@pytest.fixture
def yes():
    def _yes(client, message, words=None):
        return client.post(f"/v1/chat/messages/{message['id']}/yes", json={"words": words})

    return _yes


def cards(client) -> list[dict]:
    return [m["card"] for m in client.get("/v1/chat/messages").json() if m["card"]]
