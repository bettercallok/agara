"""
Reminder store. In-memory for now; swap for Postgres (0023_reminders.sql).
"""
from __future__ import annotations

from typing import Iterable
from uuid import UUID

from app.features.reminders.models import Reminder, ReminderState

_STORE: dict[UUID, Reminder] = {}


def put(r: Reminder) -> Reminder:
    _STORE[r.id] = r
    return r


def get(reminder_id: UUID) -> Reminder | None:
    return _STORE.get(reminder_id)


def set_state(reminder_id: UUID, state: ReminderState) -> Reminder | None:
    r = _STORE.get(reminder_id)
    if r is None:
        return None
    updated = r.model_copy(update={"state": state})
    _STORE[reminder_id] = updated
    return updated


def pending_for_owner(owner_id: UUID) -> Iterable[Reminder]:
    return (
        r for r in _STORE.values()
        if r.owner_id == owner_id and r.state == ReminderState.pending
    )


def clear() -> None:
    _STORE.clear()
