"""Reminders and calendar questions have a form of their own, next to the one for talking."""

import asyncio
from datetime import datetime, time
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest

from app.agent.errands import understand_all
from app.agent.times import When
from app.agent.understand import Request
from app.voice.sarvam import SpeechError

from ..conftest import DADI

NOW = datetime(2026, 12, 26, 12, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
WAITING = Request(intent="remind", remind_of="pay rent", reminder_id=UUID(int=5))


class TwoForms:
    def __init__(self, errand: dict, talk: dict | None = None):
        self.errand, self.talk, self.messages = errand, talk or {}, {}

    async def fill_in(self, form, instructions, said):
        is_talk = "words_to_send" in form["properties"]
        self.messages["talk" if is_talk else "errand"] = said
        return self.talk if is_talk else self.errand


def read(reader, said, earlier=None):
    return asyncio.run(understand_all(reader, said, [DADI], NOW, earlier))


def test_an_errand_comes_before_a_request_to_talk():
    errand = {"intent": "remind", "remind_of": "call Dadi", "day": "tomorrow", "at": "18:00"}
    talk = {"intent": "find_moment", "name_said": "Dadi", "person": "Dadi"}
    got = read(TwoForms(errand, talk), "Remind me to call Dadi tomorrow at 6")
    assert (got.intent, got.remind_of) == ("remind", "call Dadi")
    assert got.when == When("tomorrow", at=time(18))


@pytest.mark.parametrize("intent", ["other", None, "delete_everything"])
def test_anything_else_is_a_request_to_talk(intent):
    talk = {"intent": "find_moment", "name_said": "Dadi", "person": "Dadi"}
    got = read(TwoForms({"intent": intent}, talk), "Dadi se baat karni hai")
    assert (got.intent, got.person_id) == ("find_moment", DADI.id)


def test_each_form_only_hears_of_its_own_open_request():
    reader = TwoForms({"intent": "other"}, {"intent": "something_else"})
    read(reader, "on Sunday", Request(person_id=DADI.id))
    assert reader.messages["errand"] == "on Sunday" and "so_far" in reader.messages["talk"]
    read(reader, "on Sunday", WAITING)
    assert "pay rent" in reader.messages["errand"] and reader.messages["talk"] == "on Sunday"


def test_a_time_said_later_belongs_to_the_waiting_reminder():
    errand = {"intent": "remind", "remind_of": "pay rent", "day": "tomorrow"}
    assert read(TwoForms(errand), "tomorrow", WAITING).reminder_id == WAITING.reminder_id
    errand["remind_of"] = "buy milk"
    assert read(TwoForms(errand), "remind me to buy milk", WAITING).reminder_id is None


@pytest.mark.parametrize(("minutes", "kept"), [(10, 10), (0, None), ("10", None), (10**6, None)])
def test_only_sensible_minutes_are_kept(minutes, kept):
    errand = {"intent": "remind", "remind_of": "x", "in_minutes": minutes}
    assert read(TwoForms(errand), "x").in_minutes == kept


def test_an_ai_that_is_down_is_noticed():
    class Down:
        async def fill_in(self, *_):
            raise SpeechError("unreachable")

    with pytest.raises(SpeechError):
        read(Down(), "hello")
