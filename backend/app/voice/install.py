"""The one line that adds the voice half to the shared app: `install_voice(app, ...)`."""

from collections.abc import Awaitable, Callable
from functools import partial
from uuid import UUID

from fastapi import FastAPI
from fastapi.responses import FileResponse
from psycopg_pool import AsyncConnectionPool

from app.features.chat import api as chat_api
from app.features.chat.inbox import tell_reply
from app.features.chat.queries import MemoryChat, PostgresChat
from app.features.guest import api as guest_api
from app.features.guest.attempts import WrongGuesses
from app.features.guest.queries import MemoryGuestLinks, PostgresGuestLinks
from app.features.moments import agents
from app.features.moments import api as moments_api
from app.features.moments.allowed import MemoryAllowed, PostgresAllowed
from app.features.moments.queries import MemoryMoments, PostgresMoments
from app.features.reminders import mine_api as reminders_api
from app.features.reminders.store import MemoryReminders, PostgresReminders
from app.features.thoughts import api as thoughts_api
from app.features.thoughts.queries import MemoryThoughts, PostgresThoughts

from .budget import DailyLimit, MemorySpend, PostgresSpend
from .context import Directory, VoiceContext, signed_in_user
from .errors import NotFound, install_errors
from .files import Files, LocalFiles, SupabaseFiles, mime_of
from .logs import install_log_filter
from .sarvam import Sarvam
from .settings import VoiceSettings


def build_context(
    settings: VoiceSettings, directory: Directory, pool: AsyncConnectionPool | None = None
) -> VoiceContext:
    """Real services where they are set up. Development may run without them."""
    if pool is None and not settings.is_development:
        raise RuntimeError("Voice needs a database pool outside development.")
    sarvam = _sarvam(settings, pool)
    return VoiceContext(
        settings=settings,
        speech=sarvam,
        reader=sarvam,
        files=_files(settings),
        thoughts=PostgresThoughts(pool) if pool else MemoryThoughts(),
        guest_links=PostgresGuestLinks(pool) if pool else MemoryGuestLinks(),
        wrong_guesses=WrongGuesses(),
        moments=PostgresMoments(pool) if pool else MemoryMoments(),
        allowed=PostgresAllowed(pool) if pool else MemoryAllowed(),
        chat=PostgresChat(pool) if pool else MemoryChat(),
        reminders=PostgresReminders(pool) if pool else MemoryReminders(),
        directory=directory,
    )


def install_voice(
    app: FastAPI, context: VoiceContext, current_user: Callable[..., Awaitable[UUID]]
) -> None:
    app.state.voice = context
    app.dependency_overrides[signed_in_user] = current_user
    install_errors(app)
    install_log_filter()
    context.on_reply.append(partial(tell_reply, context))
    context.on_ask.append(partial(agents.first_look, context))
    app.include_router(chat_api.router)
    app.include_router(moments_api.router)
    app.include_router(reminders_api.router)
    app.include_router(thoughts_api.router)
    app.include_router(guest_api.owner_router)
    app.include_router(guest_api.guest_router)
    app.include_router(guest_api.page_router)
    if isinstance(context.files, LocalFiles):
        _serve_local_files(app, context.files)


def _sarvam(settings: VoiceSettings, pool: AsyncConnectionPool | None) -> Sarvam | None:
    if not settings.sarvam_api_key:
        return None
    return Sarvam(
        settings.sarvam_api_key.get_secret_value(),
        settings.sarvam_base_url,
        settings.sarvam_voice,
        DailyLimit(PostgresSpend(pool) if pool else MemorySpend(), settings.sarvam_daily_rupees),
    )


def _files(settings: VoiceSettings) -> Files:
    if settings.supabase_url and settings.supabase_service_key:
        return SupabaseFiles(
            settings.supabase_url,
            settings.supabase_service_key.get_secret_value(),
            settings.storage_bucket,
        )
    if not settings.is_development:
        raise RuntimeError("Voice needs Supabase Storage outside development.")
    return LocalFiles(settings.local_files_dir)


def _serve_local_files(app: FastAPI, files: LocalFiles) -> None:
    @app.get("/v1/files/{path:path}", include_in_schema=False)
    async def local_file(path: str, until: int, sig: str) -> FileResponse:
        found = files.open(path, until, sig)
        if found is None:
            raise NotFound("This link has expired.")
        # FileResponse answers range requests, which iPhones need before they play audio.
        # The type is ours, as Python's guess for .m4a is one that iPhones may not play.
        return FileResponse(
            found, media_type=mime_of(path), headers={"Cache-Control": "private, max-age=600"}
        )
