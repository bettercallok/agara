import uuid
from datetime import date, datetime
from typing import Annotated, Literal
from zoneinfo import available_timezones

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from agara.agent.messages import Method, Minutes, WindowIn


def _zone(v: str) -> str:
    if v not in available_timezones():
        raise ValueError("unknown time zone")
    return v


def _phone(v: str) -> str:
    v = "".join(c for c in v if c not in " -()")
    if not (v.startswith("+") and v[1:].isascii() and v[1:].isdigit() and 8 <= len(v) <= 16):
        raise ValueError("use the full number with country code, like +919876543210")
    return v


Zone = Annotated[str, AfterValidator(_zone)]
Phone = Annotated[str, AfterValidator(_phone)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]
Language = Literal["en", "hi", "hinglish"]
Words = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class SignUp(BaseModel):
    email: Email
    password: str = Field(min_length=10, max_length=200)
    name: Name
    timezone: Zone = "Asia/Kolkata"


class SignIn(BaseModel):
    email: Email
    password: str = Field(max_length=200)


class SignedIn(BaseModel):
    token: str


class Hours(Out):
    weekday: int = Field(ge=0, le=6, description="Monday is 0")
    start_minute: int = Field(ge=0, le=1439)
    end_minute: int = Field(ge=1, le=1440)


class MeOut(Out):
    id: uuid.UUID
    email: str
    name: str
    handle: str
    timezone: str
    photo_id: uuid.UUID | None
    call_hours: list[Hours] = []
    visibility: str = "private"
    calendar: Literal["unavailable", "off", "on", "needs_reconnect"] = "off"
    ai: bool = False


class MeIn(BaseModel):
    name: Name | None = None
    timezone: Zone | None = None
    photo_id: uuid.UUID | None = None
    visibility: Literal["private", "contacts"] | None = None


class PersonIn(BaseModel):
    name: Name
    phone: Phone | None = None
    timezone: Zone = "Asia/Kolkata"
    language: Language = "en"
    call_method: Method = "phone"
    photo_id: uuid.UUID | None = None


class PersonPatch(BaseModel):
    name: Name | None = None
    phone: Phone | None = None
    timezone: Zone | None = None
    language: Language | None = None
    call_method: Method | None = None
    photo_id: uuid.UUID | None = None
    nudges_paused: bool | None = None
    muted: bool | None = None


class CallOut(Out):
    id: uuid.UUID
    person_id: uuid.UUID
    starts_at: datetime
    minutes: int
    method: str
    start_url: str | None = None
    talked: bool | None


class Share(BaseModel):
    """For someone without the app: a link the user sends from their own WhatsApp."""

    url: str
    text: str
    whatsapp_url: str


class AskOut(Out):
    id: uuid.UUID
    person_id: uuid.UUID
    person_name: str = ""
    channel: str
    state: str
    minutes: int
    message: str
    method: str
    proposal: dict | None
    reply_text: str | None
    chosen_start: datetime | None
    expires_at: datetime
    created_at: datetime
    share: Share | None = None


class NudgeOut(BaseModel):
    id: uuid.UUID
    person_id: uuid.UUID
    text: str
    due_at: datetime
    state: str


class PersonOut(Out):
    id: uuid.UUID
    name: str
    phone: str | None
    timezone: str
    language: str
    call_method: str
    photo_id: uuid.UUID | None
    nudges_paused: bool
    last_talked_at: datetime | None
    connected: bool = False
    muted: bool = False
    next_call: CallOut | None = None
    open_ask: AskOut | None = None
    nudge: NudgeOut | None = None


class InboundOut(BaseModel):
    id: uuid.UUID
    from_name: str
    person_id: uuid.UUID | None
    minutes: int
    message: str
    voice_id: uuid.UUID | None
    options: list[datetime]
    expires_at: datetime


class Home(BaseModel):
    people: list[PersonOut]
    waiting_for_you: list[InboundOut]
    upcoming: list[CallOut]
    did_you_talk: list[CallOut]
    unread: int


class AskIn(BaseModel):
    person_id: uuid.UUID
    minutes: Minutes = 20
    windows: list[WindowIn] | None = Field(
        default=None, min_length=1, max_length=60, description="Leave out to use your call hours this week"
    )
    message: str = Field(default="", max_length=1000)
    voice_id: uuid.UUID | None = None
    method: Method | None = Field(default=None, description="Leave out to use the person's usual way")


class DraftIn(BaseModel):
    person_id: uuid.UUID
    text: Words


class DraftOut(BaseModel):
    message: str
    minutes: int | None
    windows: list[WindowIn]


class StartIn(BaseModel):
    start: AwareDatetime


class ReplyIn(BaseModel):
    text: Words


class SuggestIn(BaseModel):
    windows: list[WindowIn] = Field(default=[], max_length=20)
    words: str = Field(default="", max_length=1000)


class ReplyOut(BaseModel):
    """How we understood the reply. Nothing happens until the person confirms it."""

    intent: Literal["accept", "suggest", "decline", "unclear"]
    start: datetime | None = None
    windows: list[WindowIn] = []


class OutcomeIn(BaseModel):
    talked: bool


class NoteIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    call_id: uuid.UUID | None = None
    remind_on: date | None = Field(default=None, description="Set a reminder yourself instead of using AI")
    remind_text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None


class NoteOut(BaseModel):
    id: uuid.UUID
    person_id: uuid.UUID
    text: str
    created_at: datetime
    nudge: NudgeOut | None = None


class InviteOut(BaseModel):
    url: str
    expires_at: datetime


class InviteView(BaseModel):
    from_name: str


class NotificationOut(Out):
    id: uuid.UUID
    kind: str
    text: str
    ref_id: uuid.UUID | None
    created_at: datetime
    read_at: datetime | None


class LinkView(BaseModel):
    from_name: str
    has_photo: bool
    has_voice: bool
    message: str
    language: str
    timezone: str
    minutes: int
    state: Literal["open", "sent", "booked", "closed"]
    options: list[datetime] = []
    start: datetime | None = None
    method: str
    join_url: str | None = None
    can_type: bool = False


class Accepted(BaseModel):
    booked: bool
