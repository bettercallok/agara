"""How well sentences are understood: `uv run python -m app.agent.check_phrases`.

Sends each sentence in tests/phrases/listener.json to Sarvam-105B and prints the fields that came
back wrong. Takes about a minute and a rupee or two. Run it after changing the instructions.
"""

import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

from app.voice.context import Person
from app.voice.sarvam import Sarvam, SpeechError
from app.voice.settings import get_voice_settings

from .understand import NOBODY, Reader, Request, as_form, understand

PHRASES = Path(__file__).resolve().parents[2] / "tests" / "phrases" / "listener.json"
PEOPLE = [
    Person(UUID(int=number), name, "hi-IN") for number, name in enumerate(["Dadi", "Riya", "Nana"])
]
# A Friday. The sentences are written for this day.
NOW = datetime(2026, 12, 25, 11, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
# Sarvam allows 60 calls a minute for the whole account, and a follow-up makes two.
SECONDS_APART = 1.15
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
]


async def wrong_fields(reader: Reader, phrase: dict) -> dict[str, tuple]:
    earlier: Request | None = None
    if first := phrase.get("after_saying"):
        earlier = await understand(reader, first, PEOPLE, NOW)
    got = as_form(await understand(reader, phrase["said"], PEOPLE, NOW, earlier), PEOPLE)
    # A nickname that was not known, and the kind of call, only matter where the phrase has them.
    fields = FIELDS + [name for name in ("name_said", "by") if name in phrase]
    wanted = {name: phrase.get(name, USUAL.get(name)) for name in fields}
    return {name: (want, got[name]) for name, want in wanted.items() if got[name] != want}


async def main() -> int:
    settings = get_voice_settings()
    if not settings.sarvam_api_key:
        print("SARVAM_API_KEY is empty.")
        return 1
    sarvam = Sarvam(settings.sarvam_api_key.get_secret_value(), settings.sarvam_base_url)
    phrases = json.loads(PHRASES.read_text())

    async def check(place: int, phrase: dict) -> dict[str, tuple] | str:
        await asyncio.sleep(place * SECONDS_APART)
        try:
            return await wrong_fields(sarvam, phrase)
        except SpeechError as error:
            return error.reason

    results = await asyncio.gather(*(check(*item) for item in enumerate(phrases)))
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
