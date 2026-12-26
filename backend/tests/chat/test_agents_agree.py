"""The two agents look in both calendars, round after round, until a time suits both people."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.features.moments.models import Window, without
from app.voice.context import Profile

from ..conftest import OM, RIYA
from .conftest import cards

INDIA = ZoneInfo("Asia/Kolkata")


class Calendars:
    """What each person is busy with, and what was booked."""

    def __init__(self):
        self.busy: dict = {OM: [], RIYA: []}
        self.asked: list = []
        self.booked: list = []
        self.is_down = False

    async def free(self, user_id, windows):
        self.asked.append(user_id)
        if self.is_down:
            raise TimeoutError
        return without(windows, self.busy[user_id])

    async def book(self, moment):
        self.booked.append(moment.chosen_start)
        return "https://meet.google.com/abc-defg-hij"


@pytest.fixture
def calendars(context):
    context.calendars = Calendars()
    return context.calendars


@pytest.fixture
def ask(om, plan, yes):
    """Om asks Riya for a time, and says yes to the plan."""

    def _ask(**filled):
        return yes(om, plan(om, **filled), "When can we talk?").json()["card"]

    return _ask


def respond(client, card, action="answer", method="POST", **body):
    url = f"/v1/moments/{card['moment_id']}/{action}"
    return client.request(method, url, json=body or None)


def turn_down(client, card):
    answer = respond(client, card, start=None, round=card["round"])
    assert answer.status_code == 204
    return cards(client)[-1]


def at(text: str) -> datetime:
    return datetime.fromisoformat(text)


def day(ahead: int) -> Window:
    """A whole day, counted from today in India."""
    midnight = datetime.combine(datetime.now(INDIA).date(), time(), INDIA)
    return Window(midnight + timedelta(days=ahead), midnight + timedelta(days=ahead + 1))


def test_a_no_makes_both_agents_look_again_until_a_time_suits(om, riya, ask, calendars):
    ask()
    seen = []
    card = cards(riya)[-1]
    for number in range(2, 6):
        seen += card["options"]
        calendars.asked.clear()
        card = turn_down(riya, card)
        # Both calendars were looked at again, and nothing she turned down came back.
        assert {OM, RIYA} <= set(calendars.asked)
        assert card["state"] == "asking" and card["round"] == number and card["is_again"]
        assert card["options"] and not set(card["options"]) & set(seen)
        # Om's agent hears of it at the same time.
        assert cards(om)[-1]["options"] == card["options"] and cards(om)[-1]["is_mine"]

    assert respond(riya, card, start=card["options"][0], round=card["round"]).status_code == 204
    for client in (om, riya):
        assert cards(client)[-1]["state"] == "agreed"
        assert cards(client)[-1]["chosen_start"] == card["options"][0]
    assert calendars.booked == [at(card["options"][0])]


def test_new_times_are_free_in_both_calendars_and_not_next_to_a_no(riya, ask, calendars):
    ask()
    first = cards(riya)[-1]
    calendars.busy = {OM: [day(1), day(2)], RIYA: [day(3), day(4)]}
    second = turn_down(riya, first)
    for start in map(at, second["options"]):
        for busy in (day(n) for n in (1, 2, 3, 4)):
            assert not busy.start <= start < busy.end
        assert all(abs(start - at(no)) > timedelta(hours=1) for no in first["options"])


def test_her_agent_drops_times_she_is_busy_before_she_sees_them(om, riya, plan, yes, calendars):
    message = plan(om)
    offered = message["card"]["options"]
    busy = at(offered[0])
    calendars.busy[RIYA] = [Window(busy, busy + timedelta(minutes=5))]
    yes(om, message, "Hi")
    [card] = cards(riya)
    assert card["options"] == offered[1:] and not card["is_again"]


def test_when_she_is_busy_at_every_time_the_agents_find_others(om, riya, plan, yes, calendars):
    message = plan(om)
    offered = [at(o) for o in message["card"]["options"]]
    calendars.busy[RIYA] = [Window(o, o + timedelta(hours=1)) for o in offered]
    yes(om, message, "Hi")
    card = cards(riya)[-1]
    assert card["state"] == "asking" and card["options"]
    assert not {at(o) for o in card["options"]} & set(offered)
    assert cards(om)[-1]["options"] == card["options"]


def test_her_quiet_hours_count_too(riya, ask, calendars, context):
    quiet = Profile("Riya", "en-IN", quiet_hours=(time(12), time(8)))
    context.directory.profiles = context.directory.profiles | {RIYA: quiet}
    ask()
    card = cards(riya)[-1]
    for _ in range(3):
        assert all(at(o).astimezone(INDIA).hour < 12 for o in card["options"])
        card = turn_down(riya, card)


def test_om_can_let_them_look_later_when_his_days_run_out(om, riya, ask, calendars):
    ask(day="tomorrow", part="morning")
    card = cards(riya)[-1]
    for _ in range(12):
        if card["state"] == "out_of_times":
            break
        assert all(day(1).start <= at(o) < day(1).end for o in card["options"])
        card = turn_down(riya, card)
    assert card["state"] == "out_of_times" and card["options"] == []
    mine = cards(om)[-1]
    assert mine["state"] == "out_of_times"

    # Only Om said "tomorrow morning", so only he can widen it.
    assert respond(riya, mine, "later").status_code == 422
    calendars.busy[RIYA] = [day(n) for n in range(0, 12)]
    assert respond(om, mine, "later").status_code == 204
    card = cards(riya)[-1]
    # The first week was full, so they went on to the next.
    assert card["state"] == "asking" and all(at(o) >= day(12).start for o in card["options"])
    respond(riya, card, start=card["options"][0])
    assert cards(om)[-1]["state"] == "agreed"


def test_looking_later_ends_even_if_nothing_is_ever_free(om, riya, ask, calendars):
    calendars.busy[RIYA] = [Window(day(0).start, day(300).end)]
    ask()
    assert cards(riya)[-1]["state"] == "out_of_times"
    assert respond(om, cards(om)[-1], "later").status_code == 204
    assert cards(om)[-1]["state"] == "out_of_times"


def test_agents_settle_it_alone_once_she_allows_it(om, riya, ask, calendars):
    ask()
    card = cards(riya)[-1]
    # Om can't allow himself into her day.
    assert respond(om, card, "allow", "PUT").status_code == 422
    assert respond(riya, card, "allow", "PUT").status_code == 204
    assert cards(riya)[-1]["state"] == "agreed" and cards(riya)[-1]["agent_may_agree"]
    assert cards(om)[-1]["state"] == "agreed" and not cards(om)[-1]["agent_may_agree"]

    # From now on she doesn't have to tap, and her calendar still decides.
    busy = [Window(day(n).start, day(n).start + timedelta(hours=20)) for n in range(8)]
    calendars.busy[RIYA] = busy
    assert ask()["state"] == "agreed"
    agreed = at(cards(om)[-1]["chosen_start"])
    assert all(not b.start <= agreed < b.end for b in busy) and len(calendars.booked) == 2


def test_allowing_her_agent_never_agrees_blindly(om, riya, ask, calendars):
    ask()
    respond(riya, cards(riya)[-1], "allow", "PUT")
    calendars.is_down = True
    # Her calendar can't be read, so she is asked as before.
    assert ask()["state"] == "asking" and cards(riya)[-1]["state"] == "asking"


def test_she_can_take_it_back(om, riya, ask, calendars):
    ask()
    card = cards(riya)[-1]
    respond(riya, card, "allow", "PUT")
    assert respond(riya, card, "allow", "DELETE").status_code == 204
    assert not cards(riya)[-1]["agent_may_agree"]
    assert ask()["state"] == "asking"


def test_not_this_time_stops_the_agents(om, riya, ask, calendars):
    ask()
    card = cards(riya)[-1]
    assert respond(om, card, "decline").status_code == 422
    assert respond(riya, card, "decline").status_code == 204
    assert cards(om)[-1]["state"] == cards(riya)[-1]["state"] == "none_suited"
    turn_down(riya, card)
    respond(om, card, "later")
    assert cards(om)[-1]["state"] == "none_suited"


def test_an_old_screen_turns_down_nothing_new(om, riya, ask, calendars):
    ask()
    old = cards(riya)[-1]
    new = turn_down(riya, old)
    # The same tap from another phone, or a second tap.
    assert turn_down(riya, old)["options"] == new["options"]
    # A time from the old screen is no longer on offer.
    assert respond(riya, old, start=old["options"][0]).status_code == 422
    assert cards(om)[-1]["round"] == 2


def test_strangers_change_nothing(guest, om, riya, ask, calendars, app):
    from fastapi.testclient import TestClient

    ask()
    card = cards(riya)[-1]
    stranger = TestClient(app, headers={"x-user": "9"})
    for action, method in (("later", "POST"), ("decline", "POST"), ("allow", "PUT")):
        assert respond(stranger, card, action, method).status_code == 404


def test_dadi_still_ends_it_with_none_of_these(om, guest, plan, yes, calendars):
    card = yes(om, plan(om, "Dadi se baat", "Dadi"), "Hi").json()["card"]
    token = om.post(f"/v1/thoughts/{card['thought_id']}/link").json()["url"].split("/g/")[1]
    shown = guest.post(f"/v1/guest/{token}/time", json={"start": None}).json()
    # She has no calendar or agent, so she says when she is free in her own words.
    assert shown["none_suited"] and cards(om)[-1]["state"] == "none_suited"
