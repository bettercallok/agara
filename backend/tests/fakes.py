from app.voice.sarvam import Heard, SpeechError, Translated


class FakeSpeech:
    """Stands in for Sarvam. Name a step in `broken` to make it fail."""

    def __init__(self, heard="I reached home", language="en-IN", broken=()):
        self.heard, self.language, self.broken = heard, language, set(broken)
        self.calls: list[tuple] = []

    def _step(self, name, *args):
        self.calls.append((name, *args))
        if name in self.broken:
            raise SpeechError("unreachable")

    async def transcribe(self, audio, mime, keyterms=None):
        self._step("transcribe", mime, tuple(keyterms or ()))
        return Heard(self.heard, self.language)

    async def translate(self, text, source, target, speaker_gender=None):
        self._step("translate", source, target, speaker_gender)
        return Translated(f"[{target}] {text}", source or "en-IN")

    async def speak(self, text, language):
        self._step("speak", text, language)
        return b"ID3 read aloud"

    @property
    def steps(self):
        return [call[0] for call in self.calls]
