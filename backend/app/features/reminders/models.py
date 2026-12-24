from datetime import datetime
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, Field


class ReminderCondition(str, Enum):
    next_free = "next_free"  # SRS U3 / flow B
    at_time = "at_time"  # fire at a specific datetime


class ReminderState(str, Enum):
    pending = "pending"
    fired = "fired"
    cancelled = "cancelled"


class Reminder(BaseModel):
    id: str = Field(default_factory=lambda: f"r_{uuid4().hex[:8]}")
    owner_id: str
    person_id: str
    person_name: str
    condition: ReminderCondition
    at: datetime | None = None  # required when condition == at_time
    created_at: datetime
    state: ReminderState = ReminderState.pending


class CreateReminderRequest(BaseModel):
    person_id: str
    person_name: str
    condition: ReminderCondition = ReminderCondition.next_free
    at: datetime | None = None


class CreateReminderResponse(BaseModel):
    action_id: str
    confirm_text: str
