"""Dadi has no app. She hears the question on her page and taps a time."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from .conftest import RIYA_FRIEND, cards


@pytest.fixture
def asked(om, plan, yes):
    """Om asked Dadi for a time to talk. Returns the card, and the key in her link."""
    card = yes(om, plan(om, "Dadi se baat karni hai", "Dadi"), "When can we talk?").json()["card"]
    share = om.post(f"/v1/thoughts/{card['thought_id']}/link").json()
    return card, share["url"].split("/g/")[1], share


def pick(guest, token, start):
    return guest.post(f"/v1/guest/{token}/time", json={"start": start})


def test_she_taps_a_time_and_om_hears_of_it(om, guest, asked):
    card, token, share = asked
    assert card["way"] == "phone" and not card["has_app"]
    assert share["message"].startswith("Dadi, Om से बात करने का समय चुनिए")

    seen = guest.get(f"/v1/guest/{token}").json()
    # She hears the question in Hindi, and sees the times under it.
    assert seen["translation"] == "[hi-IN] When can we talk?" and seen["read_aloud_url"]
    assert seen["moment"]["options"] == card["options"] and seen["moment"]["minutes"] == 20
    assert not [key for key in seen["moment"] if key.endswith("id")]

    chosen = pick(guest, token, card["options"][2]).json()
    assert chosen["chosen_start"] == card["options"][2] and chosen["options"] == []
    latest = cards(om)[-1]
    assert (latest["state"], latest["nickname"]) == ("agreed", "Dadi")
    assert latest["chosen_start"] == card["options"][2]

    # The first tap wins, and a second one shows her what was agreed.
    again = pick(guest, token, card["options"][0])
    assert again.status_code == 200 and again.json() == chosen


def test_none_of_the_times_suit(om, guest, asked):
    card, token, _ = asked
    answer = pick(guest, token, None).json()
    assert answer["none_suited"] and answer["options"] == [] and answer["chosen_start"] is None
    assert cards(om)[-1]["state"] == "none_suited"
    assert not pick(guest, token, card["options"][0]).json()["chosen_start"]


def test_only_times_on_offer_can_be_chosen(guest, asked, context):
    _, token, _ = asked
    later = (datetime.now(UTC) + timedelta(days=30)).isoformat()
    assert pick(guest, token, later).status_code == 422
    # A time without a time zone could mean two different moments.
    assert pick(guest, token, "2026-12-27T19:00:00").status_code == 422
    [key] = context.moments.rows
    past = datetime.now(UTC) - timedelta(hours=1)
    context.moments.rows[key] = replace(context.moments.rows[key], options=[past])
    assert guest.get(f"/v1/guest/{token}").json()["moment"]["options"] == []
    assert pick(guest, token, past.isoformat()).status_code == 422


def test_a_plain_thought_has_no_times(om, guest, plan, yes):
    message = plan(om, "x", "Dadi", intent="send_thought")
    card = yes(om, message, "I'm home").json()["card"]
    token = om.post(f"/v1/thoughts/{card['thought_id']}/link").json()["url"].split("/g/")[1]
    assert guest.get(f"/v1/guest/{token}").json()["moment"] is None
    assert pick(guest, token, None).status_code == 404


def test_the_link_lasts_until_the_last_time_on_offer(om, asked, context):
    card, _, _ = asked
    context.settings = context.settings.model_copy(update={"guest_link_days": 0})
    share = om.post(f"/v1/thoughts/{card['thought_id']}/link").json()
    last = datetime.fromisoformat(card["options"][-1])
    assert datetime.fromisoformat(share["expires_at"]) == last + timedelta(days=1)


def test_her_own_words_arrive_in_the_chat(om, guest, asked):
    _, token, _ = asked
    guest.post(
        f"/v1/guest/{token}/reply",
        data={"kind": "text", "client_id": str(RIYA_FRIEND.id), "words": "रविवार को फ़ोन करना"},
    )
    reply = cards(om)[-1]
    assert (reply["kind"], reply["nickname"], reply["is_mine"]) == ("thought", "Dadi", False)
    assert reply["thought"]["translation"] == "[en-IN] रविवार को फ़ोन करना"


def test_a_meet_link_can_be_pasted_once_a_time_is_agreed(om, riya, guest, asked):
    card, token, _ = asked
    url = f"/v1/moments/{card['moment_id']}/meet-link"
    link = "https://meet.google.com/abc-defg-hij"
    assert om.put(url, json={"url": link}).status_code == 422
    pick(guest, token, card["options"][0])
    for bad in ("https://evil.example/abc", "https://meet.google.com.evil.example/abc-defg-hij"):
        assert om.put(url, json={"url": bad}).status_code == 422
    assert riya.put(url, json={"url": link}).status_code == 404
    assert om.put(url, json={"url": f" {link}?authuser=0 "}).status_code == 204
    # What follows the code is dropped, and Dadi can join from her page.
    assert guest.get(f"/v1/guest/{token}").json()["moment"]["join_url"] == link


def test_a_calendar_that_is_down_does_not_undo_the_agreement(om, guest, asked, context):
    class Broken:
        async def free(self, user_id, windows):
            raise TimeoutError

        async def book(self, moment):
            raise TimeoutError

    context.calendars = Broken()
    card, token, _ = asked
    chosen = pick(guest, token, card["options"][0]).json()
    assert chosen["chosen_start"] and chosen["join_url"] is None
    assert cards(om)[-1]["state"] == "agreed"
