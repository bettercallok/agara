"""The voice half on its own, until the shared app and login exist.

    uv run uvicorn app.voice.dev:app --reload

There is no login: the page says whether it is Om or Riya, so that two people can be tried side
by side. It therefore refuses to start outside development. Set DATABASE_URL to keep everything
after a restart, and DEMO_DATA=true to start with a few thoughts.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, nullcontext
from typing import Annotated, Literal
from uuid import UUID

from fastapi import FastAPI, Header
from fastapi.staticfiles import StaticFiles
from psycopg_pool import AsyncConnectionPool

from app.db.migrate import is_up_to_date
from app.db.pool import make_pool

from .context import Owner, Person, Profile
from .demo_data import add_demo_data
from .install import build_context, install_voice
from .settings import VoiceSettings, get_voice_settings

DEMO_USER = UUID("00000000-0000-4000-8000-000000000001")
DEMO_RIYA = UUID("00000000-0000-4000-8000-000000000002")
DEMO_CIRCLE = [
    Person(UUID("00000000-0000-4000-8000-000000000011"), "Dadi", "hi-IN", "Female"),
    Person(UUID("00000000-0000-4000-8000-000000000012"), "Ajji", "kn-IN", "Female"),
    Person(UUID("00000000-0000-4000-8000-000000000013"), "Riya", "en-IN", user_id=DEMO_RIYA),
]


class DemoDirectory:
    def __init__(self, phone: str | None = None):
        # Nana has a basic phone. Calling him in the demo rings your own number.
        nana_id = UUID("00000000-0000-4000-8000-000000000014")
        om_id = UUID("00000000-0000-4000-8000-000000000021")
        self._circles = {
            DEMO_USER: [
                *DEMO_CIRCLE,
                Person(nana_id, "Nana", "hi-IN", has_whatsapp=False, phone=phone),
            ],
            DEMO_RIYA: [Person(om_id, "Om", "en-IN", user_id=DEMO_USER)],
        }
        self._profiles = {
            DEMO_USER: Profile(name="Om", language="en-IN", phone=phone),
            DEMO_RIYA: Profile(name="Riya", language="en-IN"),
        }

    async def person(self, owner_id: UUID, person_id: UUID) -> Person | None:
        return next((p for p in self._circles.get(owner_id, []) if p.id == person_id), None)

    async def people(self, owner_id: UUID) -> list[Person]:
        return self._circles.get(owner_id, [])

    async def profile(self, owner_id: UUID) -> Profile:
        return self._profiles[owner_id]


async def demo_user(x_demo_user: Annotated[Literal["om", "riya"], Header()] = "om") -> UUID:
    return {"om": DEMO_USER, "riya": DEMO_RIYA}[x_demo_user]


def create_app(settings: VoiceSettings) -> FastAPI:
    if not settings.is_development:
        raise RuntimeError("This demo has no login. Set APP_ENV=development to run it.")
    pool = _pool(settings)
    context = build_context(settings, DemoDirectory(settings.demo_phone), pool)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with pool or nullcontext():
            if pool:
                await add_demo_users(pool)
            if settings.demo_data:
                await add_demo_data(context, DEMO_USER)
            yield

    app = FastAPI(title="AI Atlas voice", lifespan=lifespan)
    install_voice(app, context, demo_user)

    @app.get("/v1/people", tags=["demo"])
    async def people(owner: Owner) -> list[dict[str, str]]:
        return [
            {"id": str(p.id), "nickname": p.nickname, "language": p.language}
            for p in await context.directory.people(owner)
        ]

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


async def add_demo_users(pool: AsyncConnectionPool) -> None:
    """Every thought belongs to a real user, and there is no sign-up here to make one."""
    async with pool.connection() as db:
        await db.execute(
            "insert into auth.users (id) values (%s), (%s) on conflict do nothing",
            (DEMO_USER, DEMO_RIYA),
        )


def __getattr__(name: str) -> FastAPI:
    # Built when uvicorn asks for `app`, so importing this module has no side effects.
    if name == "app":
        return create_app(get_voice_settings())
    raise AttributeError(name)
