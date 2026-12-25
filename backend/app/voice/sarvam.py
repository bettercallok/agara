"""Every call we make to Sarvam: hearing, translating, reading aloud and understanding.

Logs hold the purpose, time and result of a call. Never the words, the voice or a name.
"""

import asyncio
import base64
import binascii
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from . import budget

log = logging.getLogger("agara.voice")

STT_MODEL = "saaras:v4"
TRANSLATE_MODEL = "mayura:v1"
TTS_MODEL = "bulbul:v4-flash"
CHAT_MODEL = "sarvam-105b"

CHAT_PATH = "/v2/chat/completions"
# The reason given when we have spent enough on Sarvam for one day.
DAILY_LIMIT = "daily_limit"

MAX_TRANSLATE_CHARS = 1000
MAX_SPEAK_CHARS = 2500
WAIT_SECONDS = 15
# Understanding takes about a second. Now and then one call hangs, and a second one does not.
WAIT_TO_UNDERSTAND = 6
_RETRY = {429, 500, 502, 503}

_EXTENSIONS = {
    "audio/webm": "webm",
    "audio/mp4": "m4a",
    "audio/ogg": "ogg",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/aac": "aac",
}


# Hindi and many other languages change a verb with the speaker: "पहुँच गया" or "पहुँच गई".
Gender = Literal["Male", "Female"]


class SpeechError(Exception):
    """A Sarvam call that did not work. `reason` is safe to log and to store."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Heard:
    text: str
    language: str | None


@dataclass(frozen=True)
class Translated:
    text: str
    source_language: str | None


class Sarvam:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.sarvam.ai",
        voice: str | None = None,
        limit: budget.DailyLimit | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        retry_after: float = 0.8,
    ):
        self._voice = voice
        self._limit = limit
        self._retry_after = retry_after
        self._http = httpx.AsyncClient(
            base_url=base_url,
            headers={"api-subscription-key": api_key},
            timeout=WAIT_SECONDS,
            transport=transport,
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def transcribe(self, audio: bytes, mime: str, keyterms: list[str] | None = None) -> Heard:
        # Browsers say "audio/webm;codecs=opus"; the documented formats have no parameters.
        plain = mime.split(";")[0].strip().lower()
        # Not "codemix": English words inside Hindi made Mayura change the meaning. "Phone करना,
        # मैं घर पर रहूँगी" (call me, I'll be home) came back as "call me so I can come over".
        fields = {"model": STT_MODEL, "mode": "transcribe", "language_code": "unknown"}
        terms = [t.strip()[:64] for t in keyterms or [] if t.strip()][:50]
        if terms:
            fields["keyterms"] = json.dumps(terms, ensure_ascii=False)
        name = f"note.{_EXTENSIONS.get(plain, 'webm')}"
        body = await self._post(
            "transcribe",
            "/speech-to-text",
            budget.LISTEN,
            data=fields,
            files={"file": (name, audio, plain)},
        )
        text = _text(body, "transcript")
        if not text:
            raise SpeechError("nothing_heard")
        return Heard(text, body.get("language_code"))

    async def translate(
        self, text: str, source: str | None, target: str, speaker_gender: Gender | None = None
    ) -> Translated:
        if len(text) > MAX_TRANSLATE_CHARS:
            raise SpeechError("too_long")
        payload = {
            "input": text,
            "source_language_code": source or "auto",
            "target_language_code": target,
            "model": TRANSLATE_MODEL,
        }
        if target == "en-IN":
            # The everyday style is looser with meaning in this direction.
            payload["mode"] = "formal"
        else:
            # Warm and respectful, with no English letters left in: not "Sunday को call".
            payload |= {"mode": "modern-colloquial", "output_script": "fully-native"}
        if speaker_gender:
            payload["speaker_gender"] = speaker_gender
        body = await self._post("translate", "/translate", budget.letters(text), json=payload)
        translated = _text(body, "translated_text")
        if not translated:
            raise SpeechError("bad_answer")
        return Translated(translated, body.get("source_language_code"))

    async def speak(self, text: str, language: str) -> bytes:
        """Read text aloud. Returns MP3, which every phone can play."""
        if len(text) > MAX_SPEAK_CHARS:
            raise SpeechError("too_long")
        payload = {
            "text": text,
            "language_code": language,
            "model": TTS_MODEL,
            "output_audio_codec": "mp3",
            "speech_sample_rate": 24000,
            "pace": 0.9,
        }
        if self._voice:
            payload["speaker"] = self._voice
        body = await self._post("speak", "/text-to-speech", budget.letters(text), json=payload)
        try:
            audio = b"".join(base64.b64decode(part, validate=True) for part in body["audios"])
        except (KeyError, TypeError, ValueError, binascii.Error):
            raise SpeechError("bad_answer") from None
        if not audio:
            raise SpeechError("bad_answer")
        return audio

    async def fill_in(self, form: dict[str, Any], instructions: str, said: str) -> dict[str, Any]:
        """Read `said`, and answer in exactly the shape of `form`, a JSON schema."""
        payload = {
            "model": CHAT_MODEL,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": said},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "form", "strict": True, "schema": form},
            },
            # As quick as no thinking at all in our tests, and a little more often right.
            "reasoning_effort": "low",
            "temperature": 0,
            "max_tokens": 1500,
        }
        body = await self._post(
            "understand",
            CHAT_PATH,
            budget.UNDERSTAND,
            retry_timeout=True,
            json=payload,
            timeout=WAIT_TO_UNDERSTAND,
        )
        try:
            choice = body["choices"][0]
            filled = json.loads(choice["message"]["content"])
        except (KeyError, IndexError, TypeError, ValueError):
            raise SpeechError("bad_answer") from None
        # "length" means the answer was cut off.
        if choice.get("finish_reason") != "stop" or not isinstance(filled, dict):
            raise SpeechError("bad_answer")
        return filled

    async def _post(
        self, purpose: str, path: str, paise: int, retry_timeout: bool = False, **request
    ) -> dict:
        if self._limit and not await self._limit.allows(paise):
            log.warning("model_call purpose=%s result=%s", purpose, DAILY_LIMIT)
            raise SpeechError(DAILY_LIMIT)
        for attempt in (1, 2):
            started = time.monotonic()
            reason = "unreachable"
            retry = True
            try:
                response = await self._http.post(path, **request)
            except httpx.TimeoutException:
                # Waiting another 15 seconds rarely helps someone holding a phone.
                reason, retry = "timeout", retry_timeout
            except httpx.HTTPError:
                pass
            else:
                if response.is_success:
                    self._log(purpose, started, "ok")
                    try:
                        body = response.json()
                    except ValueError:
                        raise SpeechError("bad_answer") from None
                    if not isinstance(body, dict):
                        raise SpeechError("bad_answer")
                    return body
                reason = _error_code(response)
                retry = response.status_code in _RETRY
            self._log(purpose, started, reason)
            if not retry or attempt == 2:
                raise SpeechError(reason)
            await asyncio.sleep(self._retry_after)
        raise AssertionError("unreachable")

    @staticmethod
    def _log(purpose: str, started: float, result: str) -> None:
        ms = round((time.monotonic() - started) * 1000)
        log.info("model_call purpose=%s ms=%d result=%s", purpose, ms, result)


def _text(body: dict, field: str) -> str:
    value = body.get(field)
    return value.strip() if isinstance(value, str) else ""


def _error_code(response: httpx.Response) -> str:
    """Sarvam's short error code. Its message is dropped, as it may repeat the words sent."""
    try:
        code = response.json()["error"]["code"]
    except (ValueError, KeyError, TypeError):
        code = None
    return code if isinstance(code, str) and len(code) < 60 else f"http_{response.status_code}"
