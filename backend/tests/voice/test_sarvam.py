import asyncio
import base64
import json
import logging

import httpx
import pytest

from app.voice.budget import DailyLimit, MemorySpend
from app.voice.sarvam import Sarvam, SpeechError


def client(handler):
    return Sarvam("test-key", transport=httpx.MockTransport(handler), retry_after=0)


def test_transcribe_sends_the_documented_fields():
    seen = {}

    def handler(request):
        seen["key"] = request.headers["api-subscription-key"]
        seen["body"] = request.content.decode("utf-8", "replace")
        return httpx.Response(
            200, json={"transcript": " Main theek hoon ", "language_code": "hi-IN"}
        )

    heard = asyncio.run(client(handler).transcribe(b"abc", "audio/webm;codecs=opus", ["Dadi"]))

    assert (heard.text, heard.language) == ("Main theek hoon", "hi-IN")
    assert seen["key"] == "test-key"
    assert (
        "saaras:v4" in seen["body"] and "codemix" not in seen["body"] and '["Dadi"]' in seen["body"]
    )
    # Codec parameters are not part of any documented format.
    assert "codecs" not in seen["body"] and 'filename="note.webm"' in seen["body"]


def test_into_english_uses_the_more_exact_style():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"translated_text": "Call me"})

    asyncio.run(client(handler).translate("फ़ोन करना", "hi-IN", "en-IN", "Female"))
    assert seen["mode"] == "formal" and "output_script" not in seen
    assert seen["speaker_gender"] == "Female"


def test_translate_and_speak_use_their_own_field_names():
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        if request.url.path == "/translate":
            return httpx.Response(
                200, json={"translated_text": "नमस्ते", "source_language_code": "en-IN"}
            )
        return httpx.Response(200, json={"audios": [base64.b64encode(b"mp3").decode()]})

    async def go():
        sarvam = client(handler)
        translated = await sarvam.translate("Hello", None, "hi-IN")
        return translated, await sarvam.speak("नमस्ते", "hi-IN")

    translated, audio = asyncio.run(go())
    assert translated.text == "नमस्ते" and audio == b"mp3"
    assert bodies[0]["output_script"] == "fully-native" and "speaker_gender" not in bodies[0]
    assert bodies[0]["source_language_code"] == "auto" and bodies[0]["mode"] == "modern-colloquial"
    assert bodies[1]["text"] == "नमस्ते" and bodies[1]["language_code"] == "hi-IN"
    assert "speaker" not in bodies[1]


@pytest.mark.parametrize("status, calls", [(503, 2), (429, 2), (403, 1), (402, 1), (400, 1)])
def test_only_temporary_errors_are_tried_again(status, calls):
    count = 0

    def handler(request):
        nonlocal count
        count += 1
        return httpx.Response(
            status, json={"error": {"code": "some_error", "message": "secret words"}}
        )

    with pytest.raises(SpeechError) as error:
        asyncio.run(client(handler).translate("secret words", "en-IN", "hi-IN"))
    assert count == calls and error.value.reason == "some_error"


def test_logs_never_hold_what_was_said(caplog):
    caplog.set_level(logging.DEBUG, logger="agara.voice")

    def handler(request):
        return httpx.Response(400, json={"error": {"code": "bad", "message": "secret words"}})

    with pytest.raises(SpeechError):
        asyncio.run(client(handler).translate("secret words", "en-IN", "hi-IN"))
    assert "purpose=translate" in caplog.text and "secret" not in caplog.text


@pytest.mark.parametrize(
    "body", [{}, {"audios": None}, {"audios": ["not base64!"]}, {"audios": []}]
)
def test_a_strange_answer_is_an_error_not_a_crash(body):
    with pytest.raises(SpeechError):
        asyncio.run(client(lambda r: httpx.Response(200, json=body)).speak("hi", "hi-IN"))


FORM = {"type": "object", "properties": {"day": {"type": "string"}}}


def filled_in(content, finish_reason="stop"):
    choice = {"message": {"content": content}, "finish_reason": finish_reason}
    return httpx.Response(200, json={"choices": [choice]})


def test_a_form_is_filled_in_strictly():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content), path=request.url.path)
        return filled_in('{"day": "sunday"}')

    filled = asyncio.run(client(handler).fill_in(FORM, "Fill it in.", "Sunday please"))
    assert filled == {"day": "sunday"}
    assert seen["path"] == "/v2/chat/completions" and seen["model"] == "sarvam-105b"
    assert seen["response_format"]["json_schema"] == {
        "name": "form",
        "strict": True,
        "schema": FORM,
    }
    assert [m["role"] for m in seen["messages"]] == ["system", "user"]


@pytest.mark.parametrize(
    "answer",
    [
        filled_in('{"day": "sun', "length"),
        filled_in('{"day": "sunday"}', "length"),
        filled_in("[]"),
        filled_in(None),
        httpx.Response(200, json={"choices": []}),
    ],
)
def test_a_half_filled_form_is_an_error(answer):
    with pytest.raises(SpeechError) as error:
        asyncio.run(client(lambda r: answer).fill_in(FORM, "", ""))
    assert error.value.reason == "bad_answer"


def test_nothing_is_called_once_the_day_is_spent():
    calls = []

    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(200, json={"translated_text": "नमस्ते"})

    async def go():
        sarvam = Sarvam(
            "test-key",
            limit=DailyLimit(MemorySpend(), rupees=1),
            transport=httpx.MockTransport(handler),
        )
        await sarvam.translate("a" * 400, "en-IN", "hi-IN")  # 80 paise
        await sarvam.translate("a" * 400, "en-IN", "hi-IN")

    with pytest.raises(SpeechError) as error:
        asyncio.run(go())
    assert error.value.reason == "daily_limit" and calls == ["/translate"]


@pytest.mark.parametrize(
    "call, tries",
    [
        (lambda sarvam: sarvam.fill_in(FORM, "", ""), 2),
        (lambda sarvam: sarvam.translate("hello", "en-IN", "hi-IN"), 1),
    ],
)
def test_only_the_quick_call_is_tried_again_after_a_timeout(call, tries):
    count = 0

    def handler(request):
        nonlocal count
        count += 1
        raise httpx.ReadTimeout("slow")

    with pytest.raises(SpeechError) as error:
        asyncio.run(call(client(handler)))
    assert count == tries and error.value.reason == "timeout"
