import asyncio

import pytest

from app.voice.languages import language_of_script, normalise
from app.voice.pipeline import Voice, carry

from ..fakes import FakeSpeech

NOTE = Voice(b"audio", "audio/webm")


def run(speech, said, target="hi-IN", **options):
    result = {}

    async def save(changes):
        result.update(changes)

    asyncio.run(carry(speech, said, target, save, **options))
    return result


def test_a_voice_note_crosses_languages():
    speech = FakeSpeech()
    result = run(speech, NOTE)
    assert result["words"] == "I reached home"
    assert result["translation"] == "[hi-IN] I reached home"
    assert result["read_aloud"] and result["words_state"] == "ready"
    assert speech.steps == ["transcribe", "translate", "speak"]


def test_a_shared_language_keeps_only_the_real_voice():
    speech = FakeSpeech(heard="मैं ठीक हूँ", language="hi-IN")
    result = run(speech, NOTE)
    assert speech.steps == ["transcribe"]
    assert "translation" not in result and result["words_state"] == "ready"


def test_a_written_line_in_her_language_is_still_read_aloud():
    speech = FakeSpeech()
    result = run(speech, "मैं ठीक हूँ")
    assert speech.steps == ["speak"] and result["words_state"] == "ready"


@pytest.mark.parametrize(
    "broken, state, kept",
    [
        ("transcribe", "failed", set()),
        ("translate", "partial", {"words"}),
        ("speak", "partial", {"words", "translation"}),
    ],
)
def test_a_failed_step_keeps_everything_before_it(broken, state, kept):
    result = run(FakeSpeech(broken=[broken]), NOTE)
    assert result["words_state"] == state
    assert {k for k in ("words", "translation", "read_aloud") if k in result} == kept


def test_without_a_key_nothing_crashes():
    assert run(None, NOTE) == {"words_state": "failed"}
    assert run(None, "hello") == {"words_state": "partial"}


def test_language_codes_and_scripts():
    assert normalise("hi") == "hi-IN" and normalise("or-IN") == "od-IN"
    assert normalise("ur-IN") is None and normalise(None) is None
    assert language_of_script("मी ठीक आहे", "mr-IN") == "mr-IN"
    assert language_of_script("நான் நலம்", "hi-IN") == "ta-IN"
    # Could be English or Hinglish, so Mayura decides.
    assert language_of_script("Nani main theek hoon", "hi-IN") is None
    assert language_of_script("❤️ 123", "hi-IN") is None
