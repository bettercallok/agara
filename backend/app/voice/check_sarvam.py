"""One real call to each Sarvam model: `uv run python -m app.voice.check_sarvam`.

Reads a line aloud, listens to it, then translates it. Costs well under a rupee.
"""

import asyncio
import sys
from pathlib import Path

from .sarvam import Sarvam, SpeechError
from .settings import get_voice_settings


async def main() -> int:
    settings = get_voice_settings()
    if not settings.sarvam_api_key:
        print("SARVAM_API_KEY is empty. Copy .env.example to .env and add your key.")
        return 1
    sarvam = Sarvam(
        settings.sarvam_api_key.get_secret_value(), settings.sarvam_base_url, settings.sarvam_voice
    )
    try:
        audio = await sarvam.speak(
            "Hello Dadi, I reached home. I will call you on Sunday.", "en-IN"
        )
        out = Path(settings.local_files_dir).parent / "check.mp3"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(audio)
        print(f"bulbul  ok  {len(audio) // 1024} KB  {out}")
        heard = await sarvam.transcribe(audio, "audio/mpeg", ["Dadi"])
        print(f"saaras  ok  {heard.language}  {heard.text}")
        translated = await sarvam.translate(heard.text, "en-IN", "hi-IN")
        print(f"mayura  ok  hi-IN  {translated.text}")
    except SpeechError as error:
        print(f"Sarvam said no: {error.reason}")
        return 1
    finally:
        await sarvam.close()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
