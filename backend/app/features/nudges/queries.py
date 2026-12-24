"""
Nudge store. In-memory for now; Akshat replaces with the `nudges` table.
"""
from __future__ import annotations

from typing import Iterable

from app.features.nudges.models import Nudge, NudgeState

_STORE: dict[str, Nudge] = {}


def put(nudge: Nudge) -> Nudge:
    _STORE[nudge.id] = nudge
    return nudge


def get(nudge_id: str) -> Nudge | None:
    return _STORE.get(nudge_id)


def set_state(nudge_id: str, state: NudgeState) -> Nudge | None:
    n = _STORE.get(nudge_id)
    if n is None:
        return None
    updated = n.model_copy(update={"state": state})
    _STORE[nudge_id] = updated
    return updated


def latest_for_owner(owner_id: str) -> Iterable[Nudge]:
    return (n for n in _STORE.values() if n.owner_id == owner_id)


def latest_nudged_date_for(owner_id: str, person_id: str):
    dates = [
        n.created_at for n in _STORE.values()
        if n.owner_id == owner_id and n.person_id == person_id
    ]
    return max(dates) if dates else None


def clear() -> None:
    _STORE.clear()
