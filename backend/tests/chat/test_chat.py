import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.features.chat.models import ChatMessage
from app.features.chat.queries import MemoryChat
from app.features.moments.models import Window

from ..conftest import DADI, OM, RIYA, WEBM
from .conftest import RIYA_FRIEND, cards


def test_a_typed_request_ends_in_one_agreed_time_for_both(om, riya, plan, yes, context):
    booked = []

    class Calendars:
        async def free(self, user_id, windows):
            return windows

        async def book(self, moment):
            booked.append(moment.chosen_start)
            return "https://meet.google.com/abc-defg-hij"

    context.calendars = Calendars()
    message = plan(om, minutes=30)
    card = message["card"]
    assert (card["kind"], card["nickname"], card["minutes"], card["way"]) == (
        "plan",
        "Riya",
        30,
        "meet",
    )
    assert len(card["options"]) == 3 and card["has_app"]
    # Nothing reaches Riya before Om says yes.
    assert cards(riya) == []

    asked = yes(om, message, "When can we talk?").json()["card"]
    assert (asked["kind"], asked["state"], asked["is_mine"]) == ("moment", "asking", True)

    [arrived] = cards(riya)
    # Riya sees Om by the name she gave him, with what he said and his times.
    assert arrived["nickname"] == "Omi" and arrived["thought"]["words"] == "When can we talk?"
    assert arrived["options"] == card["options"] and arrived["thought_id"] is None

    url = f"/v1/moments/{arrived['moment_id']}/answer"
    assert riya.post(url, json={"start": card["options"][1]}).status_code == 204
    for client in (om, riya):
        latest = cards(client)[-1]
        assert latest["state"] == "agreed" and latest["chosen_start"] == card["options"][1]
        assert latest["join_url"] == "https://meet.google.com/abc-defg-hij"

    # A second tap, from another phone, changes nothing.
    riya.post(url, json={"start": card["options"][0]})
    assert cards(om)[-1]["chosen_start"] == card["options"][1] and len(booked) == 1


def test_a_voice_note_goes_along_and_plays_in_the_other_chat(om, riya, say, yes, speech):
    speech.heard, speech.language = "Riya se baat karni hai", "hi-IN"
    mine, answer = say(om, voice=True).json()
    assert mine["words"] == "Riya se baat karni hai" and om.get(mine["voice_url"]).content == WEBM
    assert answer["card"]["voice_url"] and answer["card"]["voice_ms"] == 4000

    yes(om, answer)
    [arrived] = cards(riya)
    assert riya.get(arrived["thought"]["voice_url"]).content == WEBM
    assert arrived["thought"]["translation"] == "[en-IN] Riya se baat karni hai"
    # The agent had listened already, so the note is not paid for twice.
    assert speech.steps.count("transcribe") == 1


def test_two_notes_in_a_row_each_reach_their_own_person(om, riya, guest, say, yes, speech):
    speech.heard = "Riya se baat karni hai, I got the job"
    for_riya = say(om, voice=True).json()[1]
    speech.heard = "Dadi se baat karni hai"
    # The AI wrongly takes the second note for a change to the first.
    for_dadi = say(om, voice=True, person="Dadi", is_new_request=False).json()[1]
    assert for_dadi["card"]["nickname"] == "Dadi"
    assert for_dadi["card"]["voice_words"] == "Dadi se baat karni hai"

    yes(om, for_riya)
    thought_id = yes(om, for_dadi).json()["card"]["thought_id"]
    token = om.post(f"/v1/thoughts/{thought_id}/link").json()["url"].split("/g/")[1]
    assert guest.get(f"/v1/guest/{token}").json()["words"] == "Dadi se baat karni hai"
    assert "job" in cards(riya)[0]["thought"]["words"]


def test_a_thought_reaches_the_other_chat_without_a_time(om, riya, plan, yes):
    message = plan(om, "Tell Riya I'm home", intent="send_thought", words_to_send="I'm home")
    assert message["card"]["words_to_send"] == "I'm home" and message["card"]["options"] == []
    sent = yes(om, message, "I'm home").json()["card"]
    assert sent["kind"] == "thought" and sent["is_mine"] and sent["thought"]["words"] == "I'm home"
    [arrived] = cards(riya)
    assert arrived["thought"]["words"] == "I'm home" and not arrived["is_mine"]


def test_saying_yes_twice_asks_once(om, riya, plan, yes, context):
    message = plan(om)
    first, second = yes(om, message, "Hi").json(), yes(om, message, "Hi again").json()
    assert first["card"]["moment_id"] == second["card"]["moment_id"]
    assert len(cards(riya)) == 1 and len(context.thoughts.rows) == 1


def test_a_message_sent_twice_is_answered_once(om, say, reader):
    client_id = str(uuid4())
    data = {"client_id": client_id, "words": "Riya se baat karni hai"}
    first = om.post("/v1/chat/messages", data=data).json()
    again = om.post("/v1/chat/messages", data=data).json()
    assert [m["id"] for m in first] == [m["id"] for m in again] and len(reader.asked) == 1
    assert len(om.get("/v1/chat/messages").json()) == 2


def test_a_message_cut_off_before_its_answer_is_finished_by_a_resend(om, say, context, reader):
    data = {"client_id": str(uuid4()), "words": "Riya se baat karni hai"}
    _, answer = om.post("/v1/chat/messages", data=data).json()
    context.chat.rows = {k: v for k, v in context.chat.rows.items() if str(k) != answer["id"]}
    assert om.post("/v1/chat/messages", data=data).json()[1]["id"] == answer["id"]


def test_a_change_of_mind_is_understood_with_what_came_before(om, plan, reader, yes):
    plan(om, day="sunday")
    message = plan(om, "no, Saturday", day="saturday", is_new_request=False)
    assert '"day": "sunday"' in reader.asked[-1]
    yes(om, message, "Hi")
    # Once it is sent, the next words start fresh.
    plan(om, "Dadi ko phone karna hai", "Dadi")
    assert "request_so_far" not in reader.asked[-1]


@pytest.mark.parametrize(
    "name, why", [(None, "nobody_named"), ("Rahul", "not_in_circle"), ("someone", "not_in_circle")]
)
def test_it_asks_who_and_a_tap_answers_without_ai(om, say, reader, name, why):
    reader.filled = {"name_said": name, "person": "nobody", "day": "sunday"}
    body = {"client_id": str(uuid4()), "words": "x"}
    message = om.post("/v1/chat/messages", data=body).json()[1]
    card = message["card"]
    assert (card["kind"], card["why"], card["name_said"]) == ("who", why, name)
    assert [p["nickname"] for p in card["people"]] == ["Dadi", "Riya", "Nana"]

    url = f"/v1/chat/messages/{message['id']}/person"
    assert om.post(url, json={"person_id": str(OM)}).status_code == 404
    chosen = om.post(url, json={"person_id": card["people"][1]["person_id"]}).json()["card"]
    assert (chosen["kind"], chosen["nickname"]) == ("plan", "Riya")
    assert len(reader.asked) == 1
    # They asked for Sunday, and that still counts.
    india = timedelta(hours=5, minutes=30)
    days = {
        (datetime.fromisoformat(o).astimezone(UTC) + india).weekday() for o in chosen["options"]
    }
    assert days == {6}


@pytest.mark.parametrize("reason, why", [("daily_limit", "daily_limit"), ("timeout", "no_answer")])
def test_the_chat_still_works_when_the_ai_does_not(om, say, reader, reason, why):
    reader.problem = reason
    card = say(om).json()[1]["card"]
    assert (card["kind"], card["why"]) == ("who", why)


def test_a_note_we_could_not_hear_is_kept_and_can_still_be_sent(om, riya, say, speech, yes):
    speech.broken = {"transcribe"}
    mine, answer = say(om, voice=True).json()
    assert mine["voice_url"] and mine["words"] is None and answer["card"]["kind"] == "who"
    url = f"/v1/chat/messages/{answer['id']}/person"
    chosen = om.post(url, json={"person_id": str(RIYA_FRIEND.id)}).json()
    yes(om, chosen)
    assert riya.get(cards(riya)[0]["thought"]["voice_url"]).content == WEBM


def test_no_key_means_tapping_names(om, say, context):
    context.reader = context.speech = None
    assert say(om).json()[1]["card"]["kind"] == "who"
    assert say(om, voice=True).json()[1]["card"]["kind"] == "who"


def test_someone_with_no_app_and_no_whatsapp_is_called(om, plan):
    card = plan(om, "Nana se baat karni hai", "Nana")["card"]
    assert (card["kind"], card["nickname"], card["phone"]) == ("call", "Nana", "+919876543210")
    assert datetime.fromisoformat(card["best_time"]) > datetime.now(UTC)


def test_call_now_offers_no_times(om, plan):
    card = plan(om, "Call Dadi now", "Dadi", intent="start_now")["card"]
    assert card == {"kind": "call", "nickname": "Dadi", "phone": None, "best_time": None}


def test_only_the_askers_free_times_are_offered(om, plan, context):
    in_two_days = datetime.now(UTC) + timedelta(days=2)
    start = in_two_days.replace(hour=6, minute=0, second=0, microsecond=0)
    seen = []

    class Calendars:
        async def free(self, user_id, windows):
            seen.append(user_id)
            return [Window(start, start + timedelta(minutes=20))]

    context.calendars = Calendars()
    [option] = plan(om)["card"]["options"]
    assert datetime.fromisoformat(option) == start
    # Riya's calendar is for her own agent to look at.
    assert seen == [OM]


def test_a_time_agreed_with_one_person_is_not_free_for_another(om, riya, plan, yes, guest):
    with_dadi = yes(om, plan(om, "Dadi se baat", "Dadi"), "Hi").json()["card"]
    first = with_dadi["options"][0]
    token = om.post(f"/v1/thoughts/{with_dadi['thought_id']}/link").json()["url"].split("/g/")[1]

    with_riya = yes(om, plan(om), "Hi").json()["card"]
    assert first in with_riya["options"]
    guest.post(f"/v1/guest/{token}/time", json={"start": first})

    # Riya no longer sees it, and a tap on an old screen is refused.
    [asked] = cards(riya)
    assert asked["options"] == with_riya["options"][1:]
    url = f"/v1/moments/{asked['moment_id']}/answer"
    assert riya.post(url, json={"start": first}).status_code == 422
    # Nor is it offered to the next person.
    assert first not in plan(om)["card"]["options"]


def test_both_calendars_are_checked_again_when_a_time_is_picked(om, riya, plan, yes, context):
    card = yes(om, plan(om), "Hi").json()["card"]

    class Calendars:
        busy = RIYA

        async def free(self, user_id, windows):
            return [] if user_id == self.busy else windows

        async def book(self, moment):
            return None

    context.calendars = Calendars()
    url = f"/v1/moments/{card['moment_id']}/answer"
    assert riya.post(url, json={"start": card["options"][0]}).status_code == 422
    Calendars.busy = None
    assert riya.post(url, json={"start": card["options"][0]}).status_code == 204


def test_nothing_fits_and_anything_else(om, plan, circles):
    assert plan(om, at="23:00")["card"] == {"kind": "no_times", "nickname": "Riya"}
    help_card = plan(om, "What's the weather?", None, intent="something_else")["card"]
    assert help_card == {"kind": "help", "why": "not_understood"}
    circles[OM] = []
    assert plan(om)["card"] == {"kind": "help", "why": "nobody_yet"}


def test_times_that_have_passed_are_not_sent(om, plan, yes, context):
    message = plan(om)
    key = next(k for k in context.chat.rows if str(k) == message["id"])
    row = context.chat.rows[key]
    past = row.card.model_copy(update={"options": [datetime.now(UTC) - timedelta(hours=1)]})
    context.chat.rows[key] = replace(row, card=past)
    answer = yes(om, message, "Hi")
    assert answer.status_code == 422 and "passed" in answer.json()["detail"]
    assert context.moments.rows == {}


def test_nobody_reads_or_answers_in_someone_elses_chat(om, riya, plan, yes, say):
    message = plan(om)
    assert riya.get(f"/v1/chat/messages/{message['id']}").status_code == 404
    assert yes(riya, message, "Hi").status_code == 404
    moment_id = yes(om, message, "Hi").json()["card"]["moment_id"]
    # Om cannot answer his own question.
    answer = om.post(f"/v1/moments/{moment_id}/answer", json={"start": None})
    assert answer.status_code == 422


def test_empty_and_overlong_messages_are_refused(om):
    def send(**data):
        return om.post("/v1/chat/messages", data={"client_id": str(uuid4()), **data})

    assert send(words="  ").status_code == 422
    assert send(words="a" * 801).status_code == 422
    assert om.get("/v1/chat/messages").json() == []


def test_since_only_brings_what_is_new(om, plan):
    plan(om)
    last = om.get("/v1/chat/messages").json()[-1]["created_at"]
    assert om.get("/v1/chat/messages", params={"since": last}).json() == []
    plan(om)
    assert len(om.get("/v1/chat/messages", params={"since": last}).json()) == 2


def test_a_card_about_someone_who_left_the_circle_shows_nothing(om, plan, circles):
    plan(om)
    circles[OM] = [DADI]
    assert om.get("/v1/chat/messages").json()[-1]["card"] is None


def test_the_other_agent_hears_of_a_new_request_and_a_crash_there_is_harmless(
    om, riya, plan, yes, context
):
    asked = []

    async def their_agent(moment):
        asked.append((moment.asker_id, moment.other_id, bool(moment.windows)))
        raise RuntimeError("busy")

    context.on_ask.append(their_agent)
    assert yes(om, plan(om), "Hi").status_code == 200
    assert asked == [(OM, RIYA, True)] and len(cards(riya)) == 1
    # Dadi has no agent to ask.
    yes(om, plan(om, "Dadi", "Dadi"), "Hi")
    assert len(asked) == 1


def test_the_memory_chat_keeps_the_newest():
    async def go():
        chat = MemoryChat()
        for number in range(45):
            await chat.add(ChatMessage(owner_id=OM, author="me", words=str(number)))
        return [m.words for m in await chat.latest(OM)]

    words = asyncio.run(go())
    assert len(words) == 40 and words[-1] == "44"
