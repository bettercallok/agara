"""
Reminder store. In-memory for now; Akshat replaces with the `reminders` table.
"""
from __future__ import annotations

from typing import Iterable

from app.features.reminders.models import Reminder, ReminderState

_STORE: dict[str, Reminder] = {}


def put(r: Reminder) -> Reminder:
    _STORE[r.id] = r
    return r


def get(reminder_id: str) -> Reminder | None:
    return _STORE.get(reminder_id)


def set_state(reminder_id: str, state: ReminderState) -> Reminder | None:
    r = _STORE.get(reminder_id)
    if r is None:
        return None
    updated = r.model_copy(update={"state": state})
    _STORE[reminder_id] = updated
    return updated


def pending_for_owner(owner_id: str) -> Iterable[Reminder]:
    return (
        r for r in _STORE.values()
        if r.owner_id == owner_id and r.state == ReminderState.pending
    )


def clear() -> None:
    _STORE.clear()
