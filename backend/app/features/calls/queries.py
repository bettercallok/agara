"""
Call-log store. In-memory for now; Akshat replaces with `call_logs` table.
"""
from __future__ import annotations

from app.features.calls.models import CallLog

_STORE: dict[str, CallLog] = {}


def put(log: CallLog) -> CallLog:
    _STORE[log.id] = log
    return log


def get(call_id: str) -> CallLog | None:
    return _STORE.get(call_id)


def set_talked(call_id: str, talked: bool) -> CallLog | None:
    c = _STORE.get(call_id)
    if c is None:
        return None
    updated = c.model_copy(update={"talked": talked})
    _STORE[call_id] = updated
    return updated


def clear() -> None:
    _STORE.clear()
