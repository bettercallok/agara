"""How well sentences are understood: `uv run python -m app.agent.check_phrases`.

Sends each sentence in tests/phrases to Sarvam-105B and prints the fields that came back wrong.
Takes about four minutes and a few rupees. Run it after changing the instructions. After the
command, name a file (listener, follow_up, last_person), or words that the phrases must hold.
"""

import asyncio
import json
import sys
from datetime import datetime
from itertools import accumulate
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

from app.voice.context import Person
from app.voice.sarvam import Sarvam, SpeechError
from app.voice.settings import get_voice_settings

from .errands import as_errand, understand_all
from .follow_up import Call, follow_up
from .times import When
from .understand import NOBODY, Reader, Request, as_form

PHRASES = Path(__file__).resolve().parents[2] / "tests" / "phrases"
PEOPLE = [
    Person(UUID(int=number), name, "hi-IN") for number, name in enumerate(["Dadi", "Riya", "Nana"])
]
# A Friday. The sentences are written for this day.
NOW = datetime(2026, 12, 25, 11, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
# Sarvam allows 60 calls a minute for the whole account.
SECONDS_A_CALL = 1.1
# Left out of a phrase, a field should come back like this.
USUAL = {"intent": "find_moment", "person": NOBODY, "day": "any", "part": "any"}
FIELDS = [
    "intent",
    "person",
    "minutes",
    "day",
    "date",
    "part",
    "at",
    "after",
    "before",
    "words_to_send",
    "remind_of",
    "in_minutes",
]


# What the follow_up phrases are said about.
CALLS = [
    Call(UUID(int=11), "Riya", "agreed for Sunday 27 December at 11:00"),
    Call(
        UUID(int=12),
        "Dadi",
        "the person asked them, no answer yet, on offer: Saturday 26 December at 17:00",
    ),
]
CONVERSATION = [
    "Person: Dadi se baat karni hai",
    f"You: Dadi: {CALLS[1].status}",
    "Person: I want to talk to Riya for 20 minutes",
    f"You: Riya: {CALLS[0].status}",
]


async def wrong_follow_up(reader: Reader, phrase: dict) -> dict[str, tuple]:
    names = [person.nickname for person in PEOPLE]
    found = await follow_up(reader, phrase["said"], NOW, CALLS, names, CONVERSATION)
    got: dict = {"about": found.what if found else "other"}
    if found:
        got["call"] = next((n for n, c in enumerate(CALLS, 1) if c.moment_id == found.moment_id), 0)
        got["is_busy_then"] = found.busy != When()
        when = found.busy if got["is_busy_then"] else found.wanted
        got |= {"day": when.day, "part": when.part, "at": when.at and f"{when.at:%H:%M}"}
    usual = {"call": 1, "is_busy_then": False, "day": "any", "part": "any", "at": None}
    wanted = {name: phrase.get(name, usual.get(name)) for name in got}
    return {name: (want, got[name]) for name, want in wanted.items() if got[name] != want}


async def wrong_fields(reader: Reader, phrase: dict) -> dict[str, tuple]:
    earlier: Request | None = None
    if first := phrase.get("after_saying"):
        earlier = await understand_all(reader, first, PEOPLE, NOW)
    last = PEOPLE[1] if phrase["file"] == "last_person" else None
    request = await understand_all(reader, phrase["said"], PEOPLE, NOW, earlier, last_person=last)
    got = as_form(request, PEOPLE) | as_errand(request)
    # A nickname that was not known, and the kind of call, only matter where the phrase has them.
    fields = FIELDS + [name for name in ("name_said", "by") if name in phrase]
    wanted = {name: phrase.get(name, USUAL.get(name)) for name in fields}
    return {name: (want, got[name]) for name, want in wanted.items() if got[name] != want}


def _calls(phrase: dict) -> int:
    if phrase["file"] == "follow_up":
        return 1
    return 4 if "after_saying" in phrase else 2


async def main() -> int:
    settings = get_voice_settings()
    if not settings.sarvam_api_key:
        print("SARVAM_API_KEY is empty.")
        return 1
    sarvam = Sarvam(settings.sarvam_api_key.get_secret_value(), settings.sarvam_base_url)
    files = {path.stem: json.loads(path.read_text()) for path in sorted(PHRASES.glob("*.json"))}
    phrases = [phrase | {"file": name} for name, rows in files.items() for phrase in rows]
    if only := sys.argv[1:]:
        phrases = [p for p in phrases if any(word in json.dumps(p) for word in only)]

    async def check(calls_before: int, phrase: dict) -> dict[str, tuple] | str:
        await asyncio.sleep(calls_before * SECONDS_A_CALL)
        try:
            check_one = wrong_follow_up if phrase["file"] == "follow_up" else wrong_fields
            return await check_one(sarvam, phrase)
        except SpeechError as error:
            return error.reason

    begins = accumulate(map(_calls, phrases), initial=0)
    results = await asyncio.gather(*(check(*item) for item in zip(begins, phrases, strict=False)))
    await sarvam.close()
    for phrase, result in zip(phrases, results, strict=True):
        if result:
            print(f"✗ {phrase['said']}")
            details = {"no answer": result} if isinstance(result, str) else result
            for name, detail in details.items():
                print(f"    {name}: {detail}")
    right = sum(not result for result in results)
    print(f"{right} of {len(phrases)} understood fully")
    return 0 if right == len(phrases) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
