from datetime import datetime
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class ReminderCondition(str, Enum):
    next_free = "next_free"  # SRS U3 / flow B
    at_time = "at_time"


class ReminderState(str, Enum):
    pending = "pending"
    fired = "fired"
    cancelled = "cancelled"


class Reminder(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    owner_id: UUID
    person_id: UUID
    person_name: str
    condition: ReminderCondition
    at: datetime | None = None  # required when condition == at_time
    created_at: datetime
    state: ReminderState = ReminderState.pending


class CreateReminderRequest(BaseModel):
    person_id: UUID
    person_name: str
    condition: ReminderCondition = ReminderCondition.next_free
    at: datetime | None = None


class CreateReminderResponse(BaseModel):
    action_id: UUID
    confirm_text: str
