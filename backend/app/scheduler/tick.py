"""
APScheduler wiring. The job function itself lives in nudge_job.py so it is
unit-testable without the scheduler.

TODO(akshat): in prod, the scheduler iterates over all users. For the
hackathon we schedule one demo user.
"""
from __future__ import annotations

from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler

from app.core.auth import DEMO_USER_ID
from app.core.config import Settings
from app.scheduler.nudge_job import run_for_user


def _tick(settings: Settings) -> None:
    now = datetime.now(settings.tz)
    run_for_user(DEMO_USER_ID, now)


def start_scheduler(settings: Settings) -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone=settings.default_tz)
    scheduler.add_job(
        _tick,
        "interval",
        minutes=settings.scheduler_tick_minutes,
        id="nudge_tick",
        args=[settings],
        next_run_time=datetime.now(settings.tz),  # fire once at startup
    )
    scheduler.start()
    return scheduler


def stop_scheduler(scheduler: BackgroundScheduler) -> None:
    scheduler.shutdown(wait=False)
