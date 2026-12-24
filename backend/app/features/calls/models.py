from datetime import datetime
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, Field


class CallChannel(str, Enum):
    phone = "phone"
    whatsapp = "whatsapp"


class CallLog(BaseModel):
    id: str = Field(default_factory=lambda: f"c_{uuid4().hex[:8]}")
    owner_id: str
    person_id: str
    person_name: str
    channel: CallChannel
    started_at: datetime
    talked: bool | None = None  # None = not asked yet, True/False = recorded


class StartCallRequest(BaseModel):
    person_id: str
    channel: CallChannel = CallChannel.phone
    phone: str | None = None  # used to build wa.me / tel: link
    nudge_id: str | None = None


class StartCallResponse(BaseModel):
    call_id: str
    link: str  # tel:+... or https://wa.me/...


class RecordResultRequest(BaseModel):
    talked: bool
