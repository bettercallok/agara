"""
Actions store.

TODO(akshat/gauravi): swap this in-memory dict for the `actions` table on
Postgres (migration 0024_actions.sql). The service + API only touch these
functions, so the swap is local. Match Om's pattern: an `ActionStore`
protocol with `MemoryActions` and `PostgresActions` implementations.
"""
from __future__ import annotations

from typing import Iterable
from uuid import UUID

from app.features.actions.models import Action, ActionState

_STORE: dict[UUID, Action] = {}


def put(action: Action) -> Action:
    _STORE[action.id] = action
    return action


def get(action_id: UUID) -> Action | None:
    return _STORE.get(action_id)


def set_state(action_id: UUID, state: ActionState, result: dict | None = None) -> Action | None:
    a = _STORE.get(action_id)
    if a is None:
        return None
    updated = a.model_copy(update={"state": state, "result": result})
    _STORE[action_id] = updated
    return updated


def all_for_owner(owner_id: UUID) -> Iterable[Action]:
    return (a for a in _STORE.values() if a.owner_id == owner_id)


def clear() -> None:
    _STORE.clear()
