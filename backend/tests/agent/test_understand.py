"""The checks around the AI. How well it understands is measured by app.agent.check_phrases."""

import asyncio
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from app.agent.relatives import are_different
from app.agent.understand import Request, understand
from app.voice.context import Person

from ..conftest import DADI, NANI
from ..fakes import FakeReader

NOW = datetime(2026, 12, 25, 18, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
RIYA = Person(NANI.id, "Riya", "en-IN")
OTHER_RIYA = Person(DADI.id, "riya", "en-IN")


def read(said="Riya se baat karni hai", people=(DADI, RIYA), earlier=None, voice_id=None, **filled):
    reader = FakeReader()
    reader.filled = {"name_said": "Riya", "person": "Riya"} | filled
    request = asyncio.run(understand(reader, said, list(people), NOW, earlier, voice_id))
    return request, reader


def test_a_full_request():
    request, _ = read(minutes=30, by="video", day="sunday", part="evening")
    assert request.person_id == RIYA.id
    assert (request.minutes, request.by) == (30, "video")
    assert (request.when.day, request.when.part) == ("sunday", "evening")


@pytest.mark.parametrize(
    "people, filled",
    [
        ((DADI, RIYA), {"name_said": None}),  # the AI picked someone nobody named
        ((DADI, RIYA), {"person": "nobody"}),
        ((DADI, RIYA), {"person": "Rahul"}),
        ((RIYA, OTHER_RIYA), {}),  # which one?
        ((DADI, RIYA), {"name_said": "दादाजी", "person": "Dadi"}),
    ],
)
def test_a_person_is_never_guessed(people, filled):
    request, _ = read(people=people, **filled)
    assert request.person_id is None


def test_relatives_that_differ_by_one_sound():
    assert are_different("Dada ji", "Dadi") and are_different("नानी", "Nana")
    assert not are_different("दादीजी", "Dadi") and not are_different("Granny", "Dadi")


@pytest.mark.parametrize(
    "words, sent",
    [
        ("I'm home, all fine", "I'm home, all fine"),
        ("I'm home and I love you", None),  # nobody said that
        ("", None),
    ],
)
def test_nothing_the_ai_adds_is_ever_sent(words, sent):
    request, _ = read("Tell Riya: I'm home, all fine!", intent="send_thought", words_to_send=words)
    assert request.words_to_send == sent


def test_hindi_words_are_compared_whole():
    said = "रिया को बोलो कि मैं ठीक हूँ।"
    assert read(said, words_to_send="मैं ठीक हूँ")[0].words_to_send == "मैं ठीक हूँ"
    assert read(said, words_to_send="मैं ठीक नहीं हूँ")[0].words_to_send is None


@pytest.mark.parametrize(
    "said, day",
    [
        ("Riya se kal baat karni hai", "tomorrow"),
        ("रिया से परसों बात करनी है", "day_after_tomorrow"),
        ("aaj ya kal, jab bhi", "today"),  # two days were named, so the AI's choice stands
        ("ನಾಳೆ", "today"),  # a word we don't know, so the AI's choice stands
    ],
)
def test_near_days_are_settled_by_the_word_itself(said, day):
    assert read(said, day="today")[0].when.day == day


def test_a_day_only_belongs_to_a_time_to_talk():
    assert read("Call Riya now", intent="start_now", day="today")[0].when.day == "any"


def test_values_that_make_no_sense_are_left_out():
    request, _ = read(
        intent="book_flight", minutes=9000, by="fax", day="someday", at="25:00", date="2030-01-01"
    )
    assert request.intent == "something_else" and request.minutes is None and request.by is None
    request, _ = read(minutes=True, day="someday", at="25:00", date="2030-01-01")
    assert request.minutes is None and request.when.day == "any"
    assert request.when.at is None and request.when.on is None


def test_a_limit_is_not_also_a_start():
    when = read(at="11:00", before="11:00", date="2026-12-28")[0].when
    assert (when.at, when.before, when.on) == (None, time(11), date(2026, 12, 28))


def test_a_follow_up_keeps_the_first_voice_note():
    first = Request(person_id=RIYA.id, name_said="Riya", voice_id=DADI.id)
    request, reader = read("no, Sunday", (DADI, RIYA), first, NANI.id, is_new_request=False)
    assert request.voice_id == DADI.id
    assert '"person": "Riya"' in reader.asked[0] and "<new_words>no, Sunday" in reader.asked[0]
    # A request of its own goes with its own note.
    assert read("Call Riya", (DADI, RIYA), first, NANI.id)[0].voice_id == NANI.id


def test_what_was_said_for_one_person_never_goes_to_another():
    """Found by hand: Dadi's letter held the note, and the news, that were meant for Riya."""
    for_riya = Request(
        person_id=RIYA.id, name_said="Riya", voice_id=DADI.id, words_to_send="I got the job"
    )
    # The AI takes a new request for a change to the first one, and copies its words.
    wrong = {"name_said": "Dadi", "person": "Dadi", "words_to_send": "I got the job"}
    request, _ = read(
        "Dadi se baat karni hai", (DADI, RIYA), for_riya, NANI.id, is_new_request=False, **wrong
    )
    assert request.person_id == DADI.id
    assert request.voice_id == NANI.id and request.words_to_send is None
    # Typed, so there is no note of its own to send.
    typed, _ = read("no, Dadi", (DADI, RIYA), for_riya, is_new_request=False, **wrong)
    assert typed.voice_id is None


def test_a_name_that_was_missing_can_be_added():
    nobody_yet = Request(voice_id=DADI.id, words_to_send="I got the job")
    request, _ = read("Riya", earlier=nobody_yet, is_new_request=False)
    assert (request.person_id, request.voice_id) == (RIYA.id, DADI.id)
