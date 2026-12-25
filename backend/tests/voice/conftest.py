import io
from uuid import UUID

import pytest
from fastapi import FastAPI, Header
from fastapi.testclient import TestClient
from PIL import Image

from app.features.thoughts.queries import MemoryThoughts
from app.voice.context import Person, Profile, VoiceContext
from app.voice.files import LocalFiles
from app.voice.install import install_voice
from app.voice.settings import VoiceSettings

from .fakes import FakeSpeech

OM = UUID(int=1)
RIYA = UUID(int=2)
DADI = Person(UUID(int=11), "Dadi", "hi-IN")
NANI = Person(UUID(int=12), "Nani", "ta-IN")

WEBM = b"\x1a\x45\xdf\xa3 a recording"


class FakeDirectory:
    circles = {OM: [DADI], RIYA: [NANI]}
    profiles = {OM: Profile("Om", "en-IN"), RIYA: Profile("Riya", "en-IN")}

    async def person(self, owner_id, person_id):
        return next((p for p in self.circles.get(owner_id, []) if p.id == person_id), None)

    async def people(self, owner_id):
        return self.circles.get(owner_id, [])

    async def profile(self, owner_id):
        return self.profiles[owner_id]


async def user_from_header(x_user: str = Header()) -> UUID:
    return UUID(int=int(x_user))


@pytest.fixture
def speech():
    return FakeSpeech()


@pytest.fixture
def context(tmp_path, speech):
    return VoiceContext(
        settings=VoiceSettings(_env_file=None, app_env="development", local_files_dir=tmp_path),
        speech=speech,
        files=LocalFiles(tmp_path),
        thoughts=MemoryThoughts(),
        directory=FakeDirectory(),
    )


@pytest.fixture
def app(context):
    app = FastAPI()
    install_voice(app, context, user_from_header)
    return app


@pytest.fixture
def om(app):
    return TestClient(app, headers={"x-user": "1"})


@pytest.fixture
def riya(app):
    return TestClient(app, headers={"x-user": "2"})


@pytest.fixture
def photo():
    """A photo that remembers where it was taken, as phones do."""
    image = Image.new("RGB", (2400, 1200), "teal")
    exif = Image.Exif()
    exif[0x010F] = "SecretPhone"
    exif.get_ifd(0x8825)[1] = "N"
    out = io.BytesIO()
    image.save(out, "JPEG", exif=exif)
    return out.getvalue()
