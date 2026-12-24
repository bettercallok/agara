from datetime import datetime
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


class ActionState(str, Enum):
    proposed = "proposed"
    confirmed = "confirmed"
    expired = "expired"
    rejected = "rejected"


class Action(BaseModel):
    id: str = Field(default_factory=lambda: f"a_{uuid4().hex[:8]}")
    owner_id: str
    tool: str
    arguments: dict[str, Any]
    state: ActionState = ActionState.proposed
    created_at: datetime
    expires_at: datetime
    confirm_text: str | None = None
    result: dict[str, Any] | None = None


class ConfirmResponse(BaseModel):
    id: str
    state: ActionState
    result: dict[str, Any] | None = None
