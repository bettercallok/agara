"""
Minimal app entry so Gauravi's track is runnable today.

Akshat owns the final shape of this file (spine + integrator). He will:
- add his router mounts (people, invites, board, memories, plans, guest, auth)
- add CORS / middleware / Sentry on his pass
- replace the demo auth header with Supabase JWT

For now: starts APScheduler on app startup and mounts routers as they land.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.features.actions.api import router as actions_router
from app.features.calls.api import router as calls_router
from app.features.chat.api import router as chat_router
from app.features.nudges.api import router as nudges_router
from app.features.reminders.api import router as reminders_router
from app.scheduler.tick import start_scheduler, stop_scheduler

# Importing reminders.service registers its executor with actions.
import app.features.reminders.service  # noqa: F401


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.settings = settings
    scheduler = start_scheduler(settings)
    app.state.scheduler = scheduler
    try:
        yield
    finally:
        stop_scheduler(scheduler)


app = FastAPI(title="Agara / AI Atlas", lifespan=lifespan)
install_error_handlers(app)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(actions_router)
app.include_router(nudges_router)
app.include_router(calls_router)
app.include_router(reminders_router)
app.include_router(chat_router)
# - app.features.reminders.api:router
# - app.features.chat.api:router
