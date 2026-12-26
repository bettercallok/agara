"""The whole app: login, the chat and voice notes, nudges, and the built web pages.

    uv run uvicorn app.main:app --reload
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, nullcontext, suppress

from fastapi import FastAPI, HTTPException
from psycopg.conninfo import conninfo_to_dict

from app.calendar.api import router as calendar_router
from app.calendar.calendars import GoogleCalendars
from app.calendar.tokens import GoogleTokens, MemoryCalendarAccounts, PostgresCalendarAccounts
from app.core.config import Settings, get_settings
from app.core.errors import install_error_handlers
from app.db.migrate import is_up_to_date
from app.db.pool import make_pool
from app.features.actions.api import router as actions_router
from app.features.auth.api import ready_user
from app.features.auth.api import router as account_router
from app.features.auth.queries import MemoryAccounts, PostgresAccounts
from app.features.auth.service import AccountDirectory, NoPeople
from app.features.calls.api import router as calls_router
from app.features.nudges.api import router as nudges_router

# Importing it also registers its executor with actions.
from app.features.reminders import service as _reminders  # noqa: F401
from app.features.reminders.api import router as reminders_router
from app.features.reminders.mine import keep_reminding
from app.scheduler.tick import start_scheduler, stop_scheduler
from app.voice.dev import DemoDirectory, add_demo_users
from app.voice.install import build_context, install_voice
from app.voice.settings import VoiceSettings, get_voice_settings


def create_app(settings: Settings, voice: VoiceSettings) -> FastAPI:
    if not settings.has_demo_login and not (
        settings.supabase_url and settings.supabase_publishable_key
    ):
        raise RuntimeError(
            "Set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY for login."
            " Or set APP_ENV=development and leave SUPABASE_URL empty, to use made-up people."
        )
    url = voice.database_url.get_secret_value() if voice.database_url else None
    pool = make_pool(url) if url else None
    accounts = (
        PostgresAccounts(pool, adds_users=voice.is_development and _is_on_this_computer(url))
        if pool
        else MemoryAccounts()
    )
    circle = DemoDirectory(voice.demo_phone) if settings.has_demo_login else NoPeople()

    context = build_context(voice, AccountDirectory(accounts, circle), pool)
    google = None
    if settings.google_client_id and settings.google_client_secret:
        google = GoogleTokens(
            settings.google_client_id,
            settings.google_client_secret,
            PostgresCalendarAccounts(pool) if pool else MemoryCalendarAccounts(),
        )
        context.calendars = GoogleCalendars(google.access_token, google.email)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if url and not is_up_to_date(url):
            raise RuntimeError("The database is behind. Run: uv run python -m app.db.migrate")
        async with pool or nullcontext():
            if pool and settings.has_demo_login:
                await add_demo_users(pool)
            scheduler = start_scheduler(settings)
            reminding = asyncio.create_task(keep_reminding(context))
            try:
                yield
            finally:
                reminding.cancel()
                with suppress(asyncio.CancelledError):
                    await reminding
                stop_scheduler(scheduler)

    app = FastAPI(title="Agara", lifespan=lifespan)
    app.state.settings = settings
    app.state.accounts = accounts
    app.state.google = google
    install_error_handlers(app)
    install_voice(app, context, ready_user)
    app.include_router(account_router)
    app.include_router(calendar_router)
    app.include_router(actions_router)
    app.include_router(nudges_router)
    app.include_router(calls_router)
    app.include_router(reminders_router)

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.api_route("/v1/{path:path}", methods=["GET", "POST"], include_in_schema=False)
    def no_such_address(path: str) -> None:
        # Otherwise the web page below would answer, and look like a success.
        raise HTTPException(404, "Not found")

    built = voice.guest_page.parent
    if (built / "index.html").is_file():
        # Every other address opens the web app, which has its own pages.
        app.frontend("/", directory=built, fallback="index.html")
    return app


def _is_on_this_computer(url: str) -> bool:
    host = str(conninfo_to_dict(url).get("host") or "")
    return host in ("localhost", "127.0.0.1") or host.startswith("/")


def __getattr__(name: str) -> FastAPI:
    # Built when it is first asked for, so importing this module has no side effects.
    if name == "app":
        globals()["app"] = create_app(get_settings(), get_voice_settings())
        return globals()["app"]
    raise AttributeError(name)
