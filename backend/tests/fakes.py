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


class FakeReader:
    """Stands in for the AI that understands sentences. It fills in what the test tells it to."""

    def __init__(self):
        self.filled: dict = {}
        self.asked: list[str] = []
        self.problem: str | None = None

    async def fill_in(self, form, instructions, said):
        # Each message is read with two forms at once. This is the one for talking to people.
        if "words_to_send" in form["properties"]:
            self.asked.append(said)
        if self.problem:
            raise SpeechError(self.problem)
        usual = {"intent": "find_moment", "day": "any", "part": "any", "is_new_request": True}
        return usual | self.filled
