import logging
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest

from app.features.guest.attempts import WrongGuesses
from app.voice.context import Profile
from app.voice.errors import TooMany
from app.voice.logs import install_log_filter
from app.voice.phone import international

from ..conftest import DADI, OM, WEBM, send


@pytest.fixture
def link(om):
    """A voice note from Om, shared with Dadi. Returns the path a guest calls."""
    thought_id = send(om).json()["id"]
    share = om.post(f"/v1/thoughts/{thought_id}/link").json()
    return share["url"].removeprefix("https://atlas.test/g/")


def answer(guest, token, kind="voice", file=WEBM, **fields):
    data = {"kind": kind, "client_id": str(uuid4()), **fields}
    files = {"file": ("reply", file)} if file else None
    return guest.post(f"/v1/guest/{token}/reply", data=data, files=files)


def test_dadi_opens_a_thought_and_answers_without_an_account(om, guest, link, speech):
    seen = guest.get(f"/v1/guest/{link}").json()
    assert (
        seen["from_name"] == "Om" and seen["listener_language"] == "hi-IN" and not seen["replied"]
    )
    assert guest.get(seen["voice_url"]).content == WEBM
    assert seen["translation"] == "[hi-IN] I reached home" and seen["read_aloud_url"]

    speech.heard, speech.language = "रविवार को फ़ोन करना", "hi-IN"
    assert answer(guest, link).json() == {"received": True}
    assert guest.get(f"/v1/guest/{link}").json()["replied"]

    # Om hears her real voice first, then reads her words in his language.
    reply, thought = om.get("/v1/thoughts").json()
    assert reply["from_side"] == "them" and reply["reply_to"] == thought["id"]
    assert reply["words"] == "रविवार को फ़ोन करना"
    assert reply["translation"] == "[en-IN] रविवार को फ़ोन करना"
    assert om.get(reply["voice_url"]).content == WEBM
    # Each translation speaks as the person who said it.
    spoken_as = [call[3] for call in speech.calls if call[0] == "translate"]
    assert spoken_as == ["Male", "Female"]
    assert thought["opened_at"] and reply["opened_at"] is None
    assert om.post(f"/v1/thoughts/{reply['id']}/opened").json()["opened_at"]


def test_a_guest_sees_no_ids_and_no_other_thoughts(om, guest, link):
    send(om, "text", None, words="a private draft")
    body = guest.get(f"/v1/guest/{link}")
    assert not [key for key in body.json() if key.endswith("id")]
    assert "private draft" not in body.text
    assert guest.get("/v1/thoughts").status_code == 422  # no login, so no list


def test_the_guest_sees_a_number_only_when_the_sender_shares_it(om, guest, context, link):
    thought_id = om.get("/v1/thoughts").json()[0]["id"]
    url = f"/v1/thoughts/{thought_id}/link"
    # There is nothing to share until the profile has a number we are sure of.
    assert om.patch(url, json={"share_phone": True}).status_code == 422

    context.directory.profiles = {OM: Profile("Om", "en-IN", phone="+91 98765-43210")}
    assert om.post(url).json()["my_phone"] == "+919876543210"
    assert guest.get(f"/v1/guest/{link}").json()["from_phone"] is None

    assert om.patch(url, json={"share_phone": True}).status_code == 204
    assert guest.get(f"/v1/guest/{link}").json()["from_phone"] == "+919876543210"
    # A preview shows on a locked phone, and the address is passed around.
    assert "98765" not in guest.get(f"/g/{link}").text and "98765" not in link

    om.patch(url, json={"share_phone": False})
    assert guest.get(f"/v1/guest/{link}").json()["from_phone"] is None


def test_nobody_else_can_share_your_number(om, riya, link):
    thought_id = om.get("/v1/thoughts").json()[0]["id"]
    url = f"/v1/thoughts/{thought_id}/link"
    assert riya.patch(url, json={"share_phone": True}).status_code == 404


@pytest.mark.parametrize(
    "typed, understood",
    [
        ("+91 98765 43210", "+919876543210"),
        ("+1 (415) 555-0100", "+14155550100"),
        ("98765 43210", None),  # whose country?
        ("+91 98765 43210;ext=1", None),
        ("+", None),
        (None, None),
    ],
)
def test_a_number_is_never_guessed(typed, understood):
    assert international(typed) == understood


def test_only_the_hash_of_a_link_is_kept(context, link):
    [stored] = context.guest_links.rows.values()
    assert link not in repr(stored) and len(link) >= 43


def test_a_cancelled_or_expired_link_says_so_kindly(om, guest, context, link):
    [key] = context.guest_links.rows
    row = context.guest_links.rows[key]
    context.guest_links.rows[key] = replace(row, expires_at=row.created_at - timedelta(1))
    assert guest.get(f"/v1/guest/{link}").status_code == 410
    context.guest_links.rows[key] = row
    thought_id = om.get("/v1/thoughts").json()[0]["id"]
    assert om.delete(f"/v1/thoughts/{thought_id}/link").status_code == 204
    gone = guest.get(f"/v1/guest/{link}")
    assert gone.status_code == 410 and "Ask for a new one" in gone.json()["detail"]
    assert answer(guest, link).status_code == 410


def test_someone_else_cannot_share_or_cancel(om, riya, link):
    thought_id = om.get("/v1/thoughts").json()[0]["id"]
    assert riya.post(f"/v1/thoughts/{thought_id}/link").status_code == 404
    assert riya.delete(f"/v1/thoughts/{thought_id}/link").status_code == 404


def test_guessing_links_is_slowed_down(guest, link):
    for _ in range(3):
        assert guest.get("/v1/guest/wrong").status_code == 404
    assert guest.get("/v1/guest/wrong").status_code == 429


def test_opening_a_real_link_often_is_never_a_guess(guest, link):
    assert {guest.get(f"/v1/guest/{link}").status_code for _ in range(10)} == {200}


def test_a_link_holds_a_few_replies_and_a_resend_is_not_a_new_one(om, guest, link):
    client_id = str(uuid4())
    assert answer(guest, link, client_id=client_id).status_code == 201
    assert answer(guest, link, "text", None, words="ठीक है").status_code == 201
    assert answer(guest, link, client_id=client_id).status_code == 201
    assert answer(guest, link).status_code == 429
    assert len(om.get("/v1/thoughts").json()) == 3


def test_a_guest_cannot_send_photos_or_junk(guest, link, photo):
    assert answer(guest, link, "photo", photo).status_code == 422
    assert answer(guest, link, file=b"MZ not audio").status_code == 422


def test_the_reply_hook_gets_the_written_words(context, guest, link):
    seen = []

    async def hook(thought):
        seen.append(thought.words)

    context.on_reply.append(hook)
    answer(guest, link)
    assert seen == ["I reached home"]


def test_whatsapp_preview_names_the_sender_but_not_the_words(om, guest, link):
    page = guest.get(f"/g/{link}")
    assert 'lang="hi"' in page.text and "Om ने आपके लिए कुछ भेजा है" in page.text
    assert "reached home" not in page.text
    assert page.headers["referrer-policy"] == "no-referrer"
    assert page.headers["cache-control"] == "no-store"
    # WhatsApp fetching a preview is not Dadi opening it.
    assert om.get("/v1/thoughts").json()[0]["opened_at"] is None


def test_preview_escapes_names_and_hides_them_on_a_dead_link(guest, context, link):
    context.directory.profiles = {OM: Profile('"><script>alert(1)</script>', "en-IN")}
    assert "<script>" not in guest.get(f"/g/{link}").text
    dead = guest.get("/g/nope")
    assert dead.status_code == 404 and "Dadi" not in dead.text


def test_share_message_is_in_her_language(om):
    thought_id = send(om, "text", None, words="hi").json()["id"]
    share = om.post(f"/v1/thoughts/{thought_id}/link").json()
    assert share["message"].startswith("Dadi, यह आपके लिए है")
    assert share["whatsapp_url"].startswith("https://wa.me/?text=Dadi%2C%20")
    assert om.get(f"/v1/thoughts/{thought_id}").json()["sent_at"]


def test_whatsapp_opens_on_her_chat_when_her_number_is_known(om, context):
    context.directory.circles = {OM: [replace(DADI, whatsapp_phone="+91 98765 43210")]}
    url = f"/v1/thoughts/{send(om, 'text', None, words='hi').json()['id']}/link"
    share = om.post(url).json()
    assert share["whatsapp_url"].startswith("https://wa.me/919876543210?text=Dadi%2C%20")
    assert share["opens_chat"] is True

    # A number we are not sure of is left out, so Om picks the chat.
    context.directory.circles = {OM: [replace(DADI, whatsapp_phone="98765 43210")]}
    share = om.post(url).json()
    assert share["whatsapp_url"].startswith("https://wa.me/?text=") and not share["opens_chat"]


def test_old_guesses_are_forgotten():
    clock = [0.0]
    guesses = WrongGuesses(limit=1, window=10, max_callers=2, clock=lambda: clock[0])
    guesses.add("a")
    with pytest.raises(TooMany):
        guesses.check("a")
    clock[0] = 11
    guesses.check("a")
    for caller in "xyz":
        guesses.add(caller)
    assert len(guesses._guesses) == 2


def test_link_keys_never_reach_the_request_log(caplog):
    install_log_filter()
    access = logging.getLogger("uvicorn.access")
    with caplog.at_level(logging.INFO, logger="uvicorn.access"):
        for path in ("/g/KEY", "/v1/guest/KEY/reply", "/v1/files/om/voice.webm?until=1&sig=KEY"):
            access.info('%s - "%s %s HTTP/%s" %d', "1.2.3.4", "GET", path, "1.1", 200)
    assert "KEY" not in caplog.text and "/v1/guest/***/reply" in caplog.text
