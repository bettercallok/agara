"""The agent knows what the chat was about, and can move or cancel a call that is agreed."""

from dataclasses import replace
from datetime import datetime, timedelta
from uuid import uuid4

import pytest

from app.agent.times import WEEKDAYS

from .conftest import cards
from .test_agents_agree import Calendars, at, day, respond


class Google(Calendars):
    def __init__(self):
        super().__init__()
        self.cancelled = []

    async def cancel(self, moment):
        self.cancelled.append((moment.chosen_start, moment.round))


@pytest.fixture
def calendars(context):
    context.calendars = Google()
    return context.calendars


@pytest.fixture
def tell_agent(reader, say):
    """Says something, with what the AI makes of each of its forms."""

    def _tell(client, words, **filled):
        # A name only counts where the test gives one.
        reader.filled = {"intent": "something_else", "name_said": None, "person": "nobody"} | filled
        body = {"client_id": str(uuid4()), "words": words}
        return client.post("/v1/chat/messages", data=body).json()[1]

    return _tell


@pytest.fixture
def agreed(om, riya, plan, yes, calendars):
    """Om and Riya have agreed on a call. Returns its card."""
    card = yes(om, plan(om), "When can we talk?").json()["card"]
    respond(riya, card, start=card["options"][0])
    return cards(om)[-1]


def tap_yes(client, message):
    return client.post(f"/v1/chat/messages/{message['id']}/yes", json={"words": None})


def test_busy_now_moves_the_call_that_was_just_agreed(om, riya, agreed, tell_agent, calendars):
    # Om's own words, from the chat where this went wrong.
    message = tell_agent(om, "I am busy now on this slot choose another", about="move", call=1)
    card = message["card"]
    assert (card["kind"], card["nickname"]) == ("move", "Riya")
    assert card["start"] == agreed["chosen_start"] and card["options"]
    assert agreed["chosen_start"] not in card["options"]
    # Riya notices nothing until Om says yes.
    assert cards(riya)[-1]["state"] == "agreed" and calendars.cancelled == []

    done = tap_yes(om, message).json()["card"]
    assert (done["state"], done["moved_from"]) == ("asking", agreed["chosen_start"])
    assert calendars.cancelled == [(at(agreed["chosen_start"]), 1)]
    asked = cards(riya)[-1]
    assert asked["options"] == card["options"] and asked["moved_from"] == agreed["chosen_start"]
    assert asked["chosen_start"] is asked["join_url"] is None

    respond(riya, asked, start=asked["options"][0], round=asked["round"])
    for client in (om, riya):
        latest = cards(client)[-1]
        assert (latest["state"], latest["chosen_start"]) == ("agreed", asked["options"][0])
    assert calendars.booked == [at(agreed["chosen_start"]), at(asked["options"][0])]


@pytest.mark.parametrize("words", ["with riya change time slot", "time badal do", "reschedule it"])
def test_plain_words_for_a_change_need_no_luck(om, agreed, tell_agent, words):
    # The AI takes it for something else.
    card = tell_agent(om, words, about="other", call=1)["card"]
    assert (card["kind"], card["nickname"]) == ("move", "Riya")


def test_when_her_agent_may_agree_one_yes_is_enough(om, riya, agreed, tell_agent, calendars):
    respond(riya, agreed, "allow", "PUT")
    tap_yes(om, tell_agent(om, "busy then", about="move", call=1))
    assert cards(om)[-1]["state"] == "agreed" and cards(riya)[-1]["state"] == "agreed"
    assert cards(om)[-1]["chosen_start"] != agreed["chosen_start"]


def test_a_day_they_are_busy_is_left_out_and_a_day_they_want_is_used(om, agreed, tell_agent):
    start = at(agreed["chosen_start"])
    in_two_days = WEEKDAYS[day(2).start.weekday()]

    said = dict(about="move", call=1, day=in_two_days, time_said=in_two_days)
    busy = tell_agent(om, f"busy on {in_two_days}", **said, is_busy_then=True)["card"]
    assert busy["options"] and all(ist(o).date() != day(2).start.date() for o in busy["options"])
    wanted = tell_agent(om, f"make it {in_two_days}", **said)["card"]
    assert wanted["options"] and all(
        ist(o).date() == day(2).start.date() for o in wanted["options"]
    )
    assert start not in map(at, wanted["options"])


def ist(text) -> datetime:
    return at(text).astimezone(day(0).start.tzinfo)


def test_the_name_they_say_decides_which_call(om, riya, guest, plan, yes, agreed, tell_agent):
    with_dadi = yes(om, plan(om, "Dadi se baat", "Dadi"), "Hi").json()["card"]

    # Dadi was talked about last, so she is the first in the list.
    def about(words, **filled):
        return tell_agent(om, words, about="cancel", **filled)["card"]["nickname"]

    assert about("cancel it", call=1) == with_dadi["nickname"] == "Dadi"
    assert about("cancel the one with Riya", call=1, name_said="riya") == "Riya"
    # The AI left the name out, and took the call that was talked about last.
    assert about("Riya wali cancel karo", call=1) == "Riya"
    # The AI mixes up two grandparents. Better to say there is no such call than cancel Dadi's.
    wrong = tell_agent(om, "Dada wali cancel karo", about="cancel", call=1, name_said="Dada")
    assert wrong["card"] == {"kind": "help", "why": "no_call"}


def test_cancelling_asks_first_and_tells_both(om, riya, agreed, tell_agent, calendars):
    message = tell_agent(om, "cancel my call with her", about="cancel", call=1)
    assert message["card"]["kind"] == "cancel" and cards(riya)[-1]["state"] == "agreed"
    tap_yes(om, message)
    assert calendars.cancelled == [(at(agreed["chosen_start"]), 1)]
    for client in (om, riya):
        latest = cards(client)[-1]
        assert (latest["state"], latest["moved_from"]) == ("cancelled", agreed["chosen_start"])
    # A second yes changes nothing, and neither does an answer from an old screen.
    tap_yes(om, message)
    respond(riya, agreed, start=agreed["chosen_start"])
    assert cards(om)[-1]["state"] == "cancelled" and len(calendars.cancelled) == 1


def test_riya_can_move_it_too_but_only_within_oms_days(om, riya, plan, yes, tell_agent, calendars):
    card = yes(om, plan(om, day="tomorrow"), "Hi").json()["card"]
    respond(riya, card, start=card["options"][0])
    moved = tell_agent(riya, "make it later", about="move", call=1)
    assert moved["card"]["nickname"] == "Omi"
    assert all(ist(o).date() == day(1).start.date() for o in moved["card"]["options"])
    other = WEEKDAYS[day(3).start.weekday()]
    said = dict(about="move", call=1, day=other, time_said=other)
    none = tell_agent(riya, f"on {other} please", **said)["card"]
    # The call she has still stands.
    assert none["options"] == [] and cards(om)[-1]["state"] == "agreed"


def test_saying_busy_to_a_question_brings_new_times(om, riya, plan, yes, tell_agent, calendars):
    asked = yes(om, plan(om), "Hi").json()["card"]
    card = tell_agent(riya, "I'm busy then", about="move", call=1)["card"]
    assert (card["kind"], card["state"], card["round"]) == ("moment", "asking", 2)
    assert not set(card["options"]) & set(asked["options"])
    assert cards(om)[-1]["options"] == card["options"]


def test_an_old_offer_to_move_undoes_nothing_newer(om, riya, agreed, tell_agent, calendars):
    first = tell_agent(om, "busy", about="move", call=1)
    second = tell_agent(om, "busy", about="move", call=1)
    tap_yes(om, first)
    asked = cards(riya)[-1]
    respond(riya, asked, start=asked["options"][0], round=asked["round"])
    tap_yes(om, second)
    assert cards(om)[-1]["state"] == "agreed" and len(calendars.cancelled) == 1


def test_asking_when_it_is_shows_the_call(om, agreed, tell_agent):
    card = tell_agent(
        om,
        "when is my call with Riya?",
        about="show",
        call=1,
        intent="see_calendar",
        name_said="Riya",
    )
    assert card["card"]["chosen_start"] == agreed["chosen_start"]


def test_asking_about_a_day_shows_the_whole_day(om, agreed, tell_agent):
    card = tell_agent(om, "Am I busy on Sunday?", about="show", call=1, intent="see_calendar")
    assert card["card"]["kind"] == "calendar"


@pytest.mark.parametrize("time_said", [None, "Sunday"])
def test_a_day_the_ai_made_up_is_dropped(om, agreed, tell_agent, time_said):
    # Really happened: "this slot" came back as busy for the whole week.
    said = dict(about="move", call=1, day="this_week", is_busy_then=True, time_said=time_said)
    made_up = tell_agent(om, "I am busy now on this slot choose another", **said)["card"]
    assert made_up["options"] == tell_agent(om, "busy", about="move", call=1)["card"]["options"]


@pytest.mark.parametrize("word", ["you", "her", None])
def test_a_greeting_is_not_about_the_last_person(om, plan, yes, tell_agent, calendars, word):
    yes(om, plan(om), "Hi")
    card = tell_agent(om, "how are you", intent="find_moment", points_back=word)["card"]
    assert card["kind"] == "who"


def test_a_reminder_or_a_new_request_is_not_taken_for_a_change(om, agreed, tell_agent):
    reminder = tell_agent(om, "remind me", intent="remind", remind_of="x", about="move", call=1)
    assert reminder["card"]["kind"] == "reminder"
    new = dict(intent="find_moment", name_said="Riya", person="Riya", about="other")
    assert tell_agent(om, "I want to talk to Riya again", **new)["card"]["kind"] == "plan"


def test_an_answer_to_an_open_plan_is_not_about_the_older_call(om, plan, agreed, tell_agent):
    plan(om, "Dadi se baat", "Dadi")
    filled = dict(intent="find_moment", name_said="Dadi", person="Dadi", is_new_request=False)
    card = tell_agent(om, "no, Sunday", about="move", call=1, day="sunday", **filled)["card"]
    assert (card["kind"], card["nickname"]) == ("plan", "Dadi")


def test_her_means_the_person_talked_about_last(om, plan, yes, tell_agent, reader, calendars):
    yes(om, plan(om), "Hi")
    said = dict(intent="find_moment", points_back="her")
    assert tell_agent(om, "talk to her on Sunday", **said)["card"]["nickname"] == "Riya"
    assert "<talked_about_last>Riya</talked_about_last>" in reader.asked[-1]


def test_someone_they_named_is_never_replaced(om, plan, yes, tell_agent, calendars):
    yes(om, plan(om), "Hi")
    said = dict(intent="find_moment", points_back="her", name_said="Rahul")
    card = tell_agent(om, "I want to talk to Rahul", **said)["card"]
    assert (card["kind"], card["name_said"]) == ("who", "Rahul")


@pytest.mark.parametrize("words", ["yes", "Yes please!", "haan bhej do", "हाँ, भेज दो", "ok do it"])
def test_a_typed_yes_sends_what_was_proposed(om, riya, plan, tell_agent, reader, calendars, words):
    plan(om)
    asked = len(reader.asked)
    card = tell_agent(om, words)["card"]
    assert (card["kind"], card["state"]) == ("moment", "asking")
    assert cards(riya)[-1]["thought"]["words"].startswith("When can we talk?")
    # No AI was needed for that.
    assert len(reader.asked) == asked


@pytest.mark.parametrize("words", ["yes but Sunday", "yes, how are you", "yesterday", "ok?? why"])
def test_a_yes_with_more_in_it_sends_nothing(om, riya, plan, tell_agent, calendars, words):
    plan(om)
    tell_agent(om, words)
    assert cards(riya) == []


def test_a_typed_no_changes_nothing(om, riya, agreed, tell_agent, calendars):
    tell_agent(om, "cancel it", about="cancel", call=1)
    card = tell_agent(om, "nahi, rehne do")["card"]
    assert card == {"kind": "help", "why": "left_alone"}
    assert cards(riya)[-1]["state"] == "agreed" and calendars.cancelled == []
    # The offer is gone, so a yes now is not an answer to it.
    tell_agent(om, "yes")
    assert cards(riya)[-1]["state"] == "agreed"


def test_dadis_call_moves_on_her_page(om, guest, plan, yes, tell_agent, calendars):
    card = yes(om, plan(om, "Dadi se baat", "Dadi"), "Hi").json()["card"]
    token = om.post(f"/v1/thoughts/{card['thought_id']}/link").json()["url"].split("/g/")[1]
    guest.post(f"/v1/guest/{token}/time", json={"start": card["options"][0]})
    moved = tap_yes(om, tell_agent(om, "busy then", about="move", call=1)).json()["card"]
    assert moved["state"] == "asking" and not moved["has_app"]
    shown = guest.get(f"/v1/guest/{token}").json()["moment"]
    assert shown["chosen_start"] is None and shown["options"] == moved["options"]


def test_calls_that_are_over_are_not_brought_up(om, riya, agreed, tell_agent, context):
    [key] = context.moments.rows
    past = context.moments.rows[key].chosen_start - timedelta(days=30)
    context.moments.rows[key] = replace(context.moments.rows[key], chosen_start=past)
    assert tell_agent(om, "cancel it", about="cancel", call=1)["card"]["why"] == "not_understood"


def test_nobody_moves_a_call_they_are_not_in(om, riya, agreed, tell_agent):
    message = tell_agent(om, "busy", about="move", call=1)
    assert tap_yes(riya, message).status_code == 404
