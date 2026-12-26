import io
import os
from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import psycopg
import pytest
from fastapi import FastAPI, Header
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings
from app.db.migrate import migrate
from app.features.chat.queries import MemoryChat
from app.features.guest.attempts import WrongGuesses
from app.features.guest.queries import MemoryGuestLinks
from app.features.moments.allowed import MemoryAllowed
from app.features.moments.queries import MemoryMoments
from app.features.reminders.store import MemoryReminders
from app.features.thoughts.queries import MemoryThoughts
from app.voice.context import Person, Profile, VoiceContext
from app.voice.files import LocalFiles
from app.voice.install import install_voice
from app.voice.settings import VoiceSettings

from .fakes import FakeReader, FakeSpeech

# Tests never read your own .env, so they give the same answer on every computer.
Settings.model_config["env_file"] = None
VoiceSettings.model_config["env_file"] = None
os.environ["APP_ENV"] = "development"
for name in ("SUPABASE_URL", "DATABASE_URL", "SARVAM_API_KEY", "CALENDAR_PROVIDER"):
    os.environ.pop(name, None)

OM = UUID(int=1)
RIYA = UUID(int=2)
DADI = Person(UUID(int=11), "Dadi", "hi-IN", "Female")
NANI = Person(UUID(int=12), "Nani", "ta-IN")

SUPABASE_STUB = Path(__file__).parents[1] / "db" / "local" / "supabase_stub.sql"

WEBM = b"\x1a\x45\xdf\xa3 a recording"

TZ = ZoneInfo("Asia/Kolkata")


# -- Gauravi's fixtures ------------------------------------------------------
@pytest.fixture
def tz() -> ZoneInfo:
    return TZ


@pytest.fixture
def today_10am() -> datetime:
    """A deterministic reference moment for slot/rhythm tests."""
    return datetime(2026, 12, 25, 10, 0, tzinfo=TZ)


# -- Om's fixtures (voice / chat / moments) ---------------------------------
class FakeDirectory:
    circles = {OM: [DADI], RIYA: [NANI]}
    profiles = {OM: Profile("Om", "en-IN", gender="Male"), RIYA: Profile("Riya", "en-IN")}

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
def reader():
    return FakeReader()


@pytest.fixture
def context(tmp_path, speech, reader):
    template = tmp_path / "guest.html"
    template.write_text('<html lang="en"><head><!--preview--></head></html>')
    return VoiceContext(
        settings=VoiceSettings(
            _env_file=None,
            app_env="development",
            public_url="https://atlas.test",
            local_files_dir=tmp_path,
            guest_replies_per_link=2,
            guest_page=template,
        ),
        speech=speech,
        reader=reader,
        files=LocalFiles(tmp_path),
        thoughts=MemoryThoughts(),
        guest_links=MemoryGuestLinks(),
        wrong_guesses=WrongGuesses(limit=3),
        moments=MemoryMoments(),
        allowed=MemoryAllowed(),
        chat=MemoryChat(),
        reminders=MemoryReminders(),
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
def guest(app):
    """Someone with the link, and no account."""
    return TestClient(app)


def send(client, kind="voice", file=WEBM, person=DADI, **fields):
    data = {"person_id": str(person.id), "kind": kind, "client_id": str(uuid4()), **fields}
    files = {"file": ("upload", file, "application/octet-stream")} if file else None
    return client.post("/v1/thoughts", data=data, files=files)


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


@pytest.fixture
def empty_database_url():
    """A Postgres with nothing in it yet. Tests that need one are skipped without it.

    docker compose up -d --wait test-db
    TEST_DATABASE_URL=postgresql://postgres:local@localhost:55432/agara_test uv run pytest
    """
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    with psycopg.connect(url, autocommit=True) as db:
        if not db.info.dbname.endswith("_test"):
            pytest.fail("Refusing to wipe a database whose name does not end in _test.")
        db.execute("drop schema if exists auth, storage, public cascade; create schema public")
        db.execute(SUPABASE_STUB.read_text())
    return url


@pytest.fixture
def database_url(empty_database_url):
    """The same, with every migration run."""
    migrate(empty_database_url)
    return empty_database_url
