"""
Call-log store. In-memory for now; swap for Postgres (0022_call_logs.sql).
"""
from __future__ import annotations

from uuid import UUID

from app.features.calls.models import CallLog

_STORE: dict[UUID, CallLog] = {}


def put(log: CallLog) -> CallLog:
    _STORE[log.id] = log
    return log


def get(call_id: UUID) -> CallLog | None:
    return _STORE.get(call_id)


def set_talked(call_id: UUID, talked: bool) -> CallLog | None:
    c = _STORE.get(call_id)
    if c is None:
        return None
    updated = c.model_copy(update={"talked": talked})
    _STORE[call_id] = updated
    return updated


def clear() -> None:
    _STORE.clear()
