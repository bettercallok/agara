from datetime import datetime
from enum import Enum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class CallChannel(str, Enum):
    phone = "phone"
    whatsapp = "whatsapp"


class CallLog(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    owner_id: UUID
    person_id: UUID
    person_name: str
    channel: CallChannel
    started_at: datetime
    talked: bool | None = None


class StartCallRequest(BaseModel):
    person_id: UUID
    channel: CallChannel = CallChannel.phone
    phone: str | None = None  # built into tel:/wa.me link
    nudge_id: UUID | None = None


class StartCallResponse(BaseModel):
    call_id: UUID
    link: str


class RecordResultRequest(BaseModel):
    talked: bool
