"""Speech, then translation, then read aloud. Each step is saved as soon as it is done.

The person's own voice never waits for this. If a step fails, everything before it is kept:
Dadi can still play the real voice when Sarvam is down.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Protocol

from .languages import language_of_script, normalise
from .sarvam import Gender, Heard, SpeechError, Translated


class Speech(Protocol):
    async def transcribe(
        self, audio: bytes, mime: str, keyterms: list[str] | None = None
    ) -> Heard: ...
    async def translate(
        self, text: str, source: str | None, target: str, speaker_gender: Gender | None = None
    ) -> Translated: ...
    async def speak(self, text: str, language: str) -> bytes: ...


@dataclass(frozen=True)
class Voice:
    audio: bytes
    mime: str


Save = Callable[[dict[str, Any]], Awaitable[None]]


async def carry(
    speech: Speech | None,
    said: Voice | str,
    listener_language: str,
    save: Save,
    *,
    has_voice: bool = False,
    keyterms: list[str] | None = None,
    speaker_gender: Gender | None = None,
) -> None:
    """Find the words in `said` and carry them into the listener's language.

    `has_voice` is true when `said` is text but a real recording exists, which happens after
    a person corrects the written words. `save` receives only the fields that changed.
    Words end as `ready`, `partial` (some steps worked) or `failed` (nothing did).
    """
    if speech is None:
        await save({"words_state": "failed" if isinstance(said, Voice) else "partial"})
        return

    target = normalise(listener_language) or "en-IN"

    if isinstance(said, Voice):
        try:
            heard = await speech.transcribe(said.audio, said.mime, keyterms)
        except SpeechError:
            await save({"words_state": "failed"})
            return
        text, source = heard.text, normalise(heard.language)
        has_voice = True
        await save({"words": text, "words_language": source})
    else:
        text, source = said, language_of_script(said, target)
        if source:
            await save({"words_language": source})

    to_read = text
    if source != target:
        try:
            result = await speech.translate(text, source, target, speaker_gender)
        except SpeechError:
            await save({"words_state": "partial"})
            return
        found = normalise(result.source_language)
        changes: dict[str, Any] = {}
        if source is None and found:
            source = found
            changes["words_language"] = found
        # English sent to an English reader comes back unchanged. There is nothing to show twice.
        if result.text != text:
            changes["translation"] = to_read = result.text
        if changes:
            await save(changes)

    # When both share a language, the real voice is better than any voice we could make.
    if has_voice and to_read == text:
        await save({"words_state": "ready"})
        return

    try:
        audio = await speech.speak(to_read, target)
    except SpeechError:
        await save({"words_state": "partial"})
        return
    await save({"read_aloud": audio, "words_state": "ready"})
