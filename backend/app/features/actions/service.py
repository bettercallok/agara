"""
Propose-confirm-execute flow for every agent write.

propose_action(...) records a pending Action and returns its id. The
confirm_action(...) call runs the registered executor and marks it confirmed.
Writes happen only after confirm — SRS §4, step 5/6.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, Callable
from uuid import UUID

from app.core.errors import NotAllowed, ToolRejected
from app.features.actions import queries
from app.features.actions.models import Action, ActionState

Executor = Callable[[UUID, dict[str, Any]], dict[str, Any]]
_EXECUTORS: dict[str, Executor] = {}

DEFAULT_TTL = timedelta(hours=24)


def register_executor(tool: str, fn: Executor) -> None:
    _EXECUTORS[tool] = fn


def clear_executors() -> None:
    _EXECUTORS.clear()


def propose_action(
    owner_id: UUID,
    tool: str,
    arguments: dict[str, Any],
    confirm_text: str | None = None,
    ttl: timedelta = DEFAULT_TTL,
) -> UUID:
    now = datetime.now(UTC)
    action = Action(
        owner_id=owner_id,
        tool=tool,
        arguments=arguments,
        created_at=now,
        expires_at=now + ttl,
        confirm_text=confirm_text,
    )
    queries.put(action)
    return action.id


def get_action(owner_id: UUID, action_id: UUID) -> Action:
    a = queries.get(action_id)
    if a is None:
        raise ToolRejected("action not found")
    if a.owner_id != owner_id:
        raise NotAllowed("action belongs to someone else")
    return a


def confirm_action(owner_id: UUID, action_id: UUID) -> Action:
    a = get_action(owner_id, action_id)
    now = datetime.now(UTC)
    if a.state != ActionState.proposed:
        return a  # idempotent
    if now > a.expires_at:
        return queries.set_state(action_id, ActionState.expired) or a

    executor = _EXECUTORS.get(a.tool)
    if executor is None:
        raise ToolRejected(f"no executor registered for tool {a.tool}")

    result = executor(owner_id, a.arguments)
    return queries.set_state(action_id, ActionState.confirmed, result=result) or a


def reject_action(owner_id: UUID, action_id: UUID) -> Action:
    get_action(owner_id, action_id)  # permission check
    return queries.set_state(action_id, ActionState.rejected) or Action.model_construct()
