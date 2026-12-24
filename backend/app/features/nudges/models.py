from datetime import datetime
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, Field


class NudgeState(str, Enum):
    pending = "pending"  # scheduler created it
    opened = "opened"  # user tapped
    acted = "acted"  # a call was started from it
    dismissed = "dismissed"  # user swiped away


class Nudge(BaseModel):
    id: str = Field(default_factory=lambda: f"n_{uuid4().hex[:8]}")
    owner_id: str
    person_id: str
    person_name: str
    reason: str
    created_at: datetime
    state: NudgeState = NudgeState.pending


class NudgeView(BaseModel):
    """What the frontend renders on the nudge screen."""

    id: str
    person_name: str
    reason: str
    created_at: datetime
    state: NudgeState
