"""The voice half on its own, until the shared app and login exist.

    uv run uvicorn app.voice.dev:app --reload

Signs everyone in as one demo user, so it refuses to start outside development. Set
DEMO_DATA=true to start with a few thoughts.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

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
    async def person(self, owner_id: UUID, person_id: UUID) -> Person | None:
        return next((p for p in DEMO_CIRCLE if p.id == person_id), None)

    async def people(self, owner_id: UUID) -> list[Person]:
        return DEMO_CIRCLE

    async def profile(self, owner_id: UUID) -> Profile:
        return Profile(name="Om", language="en-IN")


async def demo_user() -> UUID:
    return DEMO_USER


def create_app(settings: VoiceSettings) -> FastAPI:
    if not settings.is_development:
        raise RuntimeError("This demo has no login. Set APP_ENV=development to run it.")
    context = build_context(settings, DemoDirectory())

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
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


def __getattr__(name: str) -> FastAPI:
    # Built when uvicorn asks for `app`, so importing this module has no side effects.
    if name == "app":
        return create_app(get_voice_settings())
    raise AttributeError(name)
