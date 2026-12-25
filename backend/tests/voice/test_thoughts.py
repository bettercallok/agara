import io
from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.features.thoughts.models import now
from app.features.thoughts.service import STUCK_AFTER
from app.voice.context import signed_in_user

from ..conftest import NANI, WEBM, send


def test_a_voice_note_is_kept_exactly_and_gains_words(om, speech):
    sent = send(om, duration_ms=4200)
    assert sent.status_code == 201
    # The phone hears back before any AI has run.
    assert sent.json()["words_state"] == "pending"

    thought = om.get(f"/v1/thoughts/{sent.json()['id']}").json()
    assert thought["words"] == "I reached home"
    assert thought["translation"] == "[hi-IN] I reached home"
    assert thought["words_state"] == "ready" and thought["duration_ms"] == 4200
    assert om.get(thought["voice_url"]).content == WEBM
    assert om.get(thought["read_aloud_url"]).headers["content-type"] == "audio/mpeg"
    assert speech.calls[0] == ("transcribe", "audio/webm", ("Dadi",))


@pytest.mark.parametrize(
    "recording, mime", [(WEBM, "audio/webm"), (b"\x00\x00\x00\x20ftypM4A ", "audio/mp4")]
)
def test_a_recording_is_served_as_a_type_phones_play(om, recording, mime):
    url = om.get(f"/v1/thoughts/{send(om, file=recording).json()['id']}").json()["voice_url"]
    played = om.get(url, headers={"Range": "bytes=0-3"})
    assert played.headers["content-type"] == mime and played.status_code == 206


def test_the_voice_note_survives_when_sarvam_is_down(om, speech):
    speech.broken = {"transcribe"}
    thought_id = send(om).json()["id"]
    thought = om.get(f"/v1/thoughts/{thought_id}").json()
    assert thought["words_state"] == "failed" and om.get(thought["voice_url"]).status_code == 200

    speech.broken = set()
    om.post(f"/v1/thoughts/{thought_id}/words")
    assert om.get(f"/v1/thoughts/{thought_id}").json()["words_state"] == "ready"


def test_sending_twice_after_a_bad_signal_keeps_one(om, speech):
    client_id = str(uuid4())
    first, second = send(om, client_id=client_id), send(om, client_id=client_id)
    assert first.json()["id"] == second.json()["id"]
    assert len(om.get("/v1/thoughts").json()) == 1 and speech.steps.count("transcribe") == 1


def test_corrected_words_are_carried_again(om, speech):
    thought_id = send(om).json()["id"]
    fixed = om.patch(f"/v1/thoughts/{thought_id}", json={"words": "I reached Pune"})
    assert fixed.json()["translation"] is None and fixed.json()["words_state"] == "pending"
    thought = om.get(f"/v1/thoughts/{thought_id}").json()
    assert thought["translation"] == "[hi-IN] I reached Pune"
    assert speech.steps.count("transcribe") == 1
    assert om.get(thought["voice_url"]).content == WEBM


def test_a_photo_loses_its_location_and_size(om, photo):
    thought_id = send(om, "photo", photo, words="Our new balcony").json()["id"]
    thought = om.get(f"/v1/thoughts/{thought_id}").json()
    kept = om.get(thought["photo_url"]).content
    assert b"SecretPhone" in photo and b"SecretPhone" not in kept
    with Image.open(io.BytesIO(kept)) as image:
        assert max(image.size) == 1600 and not image.getexif()
    assert thought["translation"] == "[hi-IN] Our new balcony"


def test_a_photo_without_a_caption_needs_no_ai(om, speech, photo):
    assert send(om, "photo", photo).json()["words_state"] == "ready"
    assert speech.calls == []


@pytest.mark.parametrize(
    "kind, file, fields",
    [
        ("voice", b"<html><script>", {}),
        ("voice", None, {}),
        ("voice", WEBM, {"duration_ms": 45_000}),
        ("photo", b"not a photo", {}),
        ("text", None, {"words": "   "}),
        ("text", None, {"words": "a" * 801}),
    ],
)
def test_what_cannot_be_kept_is_refused_kindly(om, kind, file, fields):
    response = send(om, kind, file, **fields)
    assert response.status_code == 422 and isinstance(response.json()["detail"], str)
    assert om.get("/v1/thoughts").json() == []


def test_nobody_else_can_reach_a_thought(om, riya):
    thought_id = send(om, "text", None, words="Just for Dadi").json()["id"]
    url = f"/v1/thoughts/{thought_id}"
    assert riya.get("/v1/thoughts").json() == []
    assert riya.get(url).status_code == 404
    assert riya.patch(url, json={"words": "changed"}).status_code == 404
    assert riya.post(f"{url}/words").status_code == 404
    assert send(om, "text", None, person=NANI, words="hi").status_code == 404


def test_file_links_cannot_be_changed(om):
    url = om.get(f"/v1/thoughts/{send(om).json()['id']}").json()["voice_url"]
    path, query = url.split("?")
    until = int(query.split("&")[0].removeprefix("until="))
    assert om.get(url.replace(str(until), str(until + 9999))).status_code == 404
    assert om.get(path.replace("voice.webm", "photo.jpg") + "?" + query).status_code == 404


def test_without_login_wired_up_everyone_is_refused(app):
    del app.dependency_overrides[signed_in_user]
    assert TestClient(app).get("/v1/thoughts").status_code == 401


def test_words_lost_to_a_restart_can_be_started_again(om, context):
    thought = send(om).json()
    url = f"/v1/thoughts/{thought['id']}"

    def lose_the_job(since):
        lost = {"words": None, "words_state": "pending", "updated_at": since}
        row = context.thoughts.rows[UUID(thought["id"])]
        context.thoughts.rows[row.id] = replace(row, **lost)

    # It may still be working, so there is nothing to offer yet.
    lose_the_job(now())
    assert om.get(url).json()["can_retry"] is False
    assert om.post(f"{url}/words").json()["words_state"] == "pending"
    assert om.get(url).json()["words"] is None

    lose_the_job(now() - STUCK_AFTER * 2)
    assert om.get(url).json()["can_retry"] is True
    om.post(f"{url}/words")
    done = om.get(url).json()
    assert done["words"] == "I reached home" and done["can_retry"] is False
