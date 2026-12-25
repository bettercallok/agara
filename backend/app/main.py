"""
Minimal app entry for Gauravi's track.

After the 26 Dec plan shift, Akshat owns the real spine (login + `install_voice`
from Om's voice package + CORS + Sentry). This file stays a dev shell that
mounts Gauravi's routers and starts the scheduler, so her tests and local
runs still work in isolation.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.features.actions.api import router as actions_router
from app.features.calls.api import router as calls_router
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


app = FastAPI(title="Agara / AI Atlas (Gauravi track)", lifespan=lifespan)
install_error_handlers(app)

app.include_router(actions_router)
app.include_router(nudges_router)
app.include_router(calls_router)
app.include_router(reminders_router)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}
