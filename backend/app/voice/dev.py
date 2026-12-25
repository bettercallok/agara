"""The voice half on its own, until the shared app and login exist.

    uv run uvicorn app.voice.dev:app --reload

Signs everyone in as one demo user, so it refuses to start outside development. Set
DATABASE_URL to keep thoughts after a restart, and DEMO_DATA=true to start with a few.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, nullcontext
from uuid import UUID

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from psycopg_pool import AsyncConnectionPool

from app.db.migrate import is_up_to_date
from app.db.pool import make_pool

from .context import Owner, Person, Profile
from .demo_data import add_demo_data
from .install import build_context, install_voice
from .settings import VoiceSettings, get_voice_settings

DEMO_USER = UUID("00000000-0000-4000-8000-000000000001")
DEMO_CIRCLE = [
    Person(UUID("00000000-0000-4000-8000-000000000011"), "Dadi", "hi-IN", "Female"),
    Person(UUID("00000000-0000-4000-8000-000000000012"), "Ajji", "kn-IN", "Female"),
    Person(UUID("00000000-0000-4000-8000-000000000013"), "Riya", "en-IN"),
]


class DemoDirectory:
    def __init__(self, phone: str | None = None):
        self._phone = phone

    async def person(self, owner_id: UUID, person_id: UUID) -> Person | None:
        return next((p for p in DEMO_CIRCLE if p.id == person_id), None)

    async def people(self, owner_id: UUID) -> list[Person]:
        return DEMO_CIRCLE

    async def profile(self, owner_id: UUID) -> Profile:
        return Profile(name="Om", language="en-IN", phone=self._phone)


async def demo_user() -> UUID:
    return DEMO_USER


def create_app(settings: VoiceSettings) -> FastAPI:
    if not settings.is_development:
        raise RuntimeError("This demo has no login. Set APP_ENV=development to run it.")
    pool = _pool(settings)
    context = build_context(settings, DemoDirectory(settings.demo_phone), pool)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with pool or nullcontext():
            if pool:
                await _add_demo_user(pool)
            if settings.demo_data:
                await add_demo_data(context, DEMO_USER)
            yield

    app = FastAPI(title="AI Atlas voice", lifespan=lifespan)
    install_voice(app, context, demo_user)

    @app.get("/v1/people", tags=["demo"])
    async def people(owner: Owner) -> list[Person]:
        return await context.directory.people(owner)

    built = settings.guest_page.parent
    if built.is_dir():
        app.mount("/", StaticFiles(directory=built))
    return app


def _pool(settings: VoiceSettings) -> AsyncConnectionPool | None:
    if settings.database_url is None:
        return None
    url = settings.database_url.get_secret_value()
    if not is_up_to_date(url):
        raise RuntimeError("The database is behind. Run: uv run python -m app.db.migrate")
    return make_pool(url)


async def _add_demo_user(pool: AsyncConnectionPool) -> None:
    """Every thought belongs to a real user, and there is no sign-up here to make one."""
    async with pool.connection() as db:
        await db.execute(
            "insert into auth.users (id) values (%s) on conflict do nothing", (DEMO_USER,)
        )


def __getattr__(name: str) -> FastAPI:
    # Built when uvicorn asks for `app`, so importing this module has no side effects.
    if name == "app":
        return create_app(get_voice_settings())
    raise AttributeError(name)
