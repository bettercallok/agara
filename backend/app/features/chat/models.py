"""The chat between a person and their agent.

A card is kept as the few facts behind it. What a person sees is worked out each time, so an
old card always shows how things stand now.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.agent.understand import Intent, Request
from app.calendar.events import CalendarEvent
from app.features.moments.models import Way, Window, now
from app.features.reminders.store import State as ReminderState
from app.features.thoughts.models import SeenThought

Author = Literal["me", "agent"]
# Why the agent asks who is meant.
WhyWho = Literal["nobody_named", "not_in_circle", "not_heard", "no_answer", "daily_limit"]
# The last three are for someone with no people yet, who can't tap a name instead.
WhyHelp = Literal[
    "not_understood",
    "nobody_yet",
    "time_passed",
    "not_heard",
    "no_answer",
    "daily_limit",
    # They have no call with that person.
    "no_call",
    # They said no to what the agent proposed.
    "left_alone",
]


class _Kept(BaseModel):
    model_config = ConfigDict(frozen=True)


class WhoCard(_Kept):
    """Asks who they mean. Tapping a name needs no AI."""

    kind: Literal["who"] = "who"
    why: WhyWho
    request: Request


class PlanCard(_Kept):
    """What the agent understood. Nothing is sent before the person says yes."""

    kind: Literal["plan"] = "plan"
    request: Request
    # Times to offer. Empty when only a thought is sent.
    options: list[datetime] = []
    way: Way = "meet"


class NoTimesCard(_Kept):
    """Nothing fits what they asked for. They can say another day."""

    kind: Literal["no_times"] = "no_times"
    request: Request


class CallCard(_Kept):
    """Someone to ring themselves, now or at `best_time`."""

    kind: Literal["call"] = "call"
    person_id: UUID
    best_time: datetime | None = None


class MomentCard(_Kept):
    """A request to talk, for either of the two people."""

    kind: Literal["moment"] = "moment"
    moment_id: UUID


class MoveCard(_Kept):
    """Other times for a call. The agreed time stands until they say yes."""

    kind: Literal["move"] = "move"
    moment_id: UUID
    # How the call stood when this was worked out. If it changed since, this is out of date.
    round: int
    start: datetime | None
    # Empty when nothing else suits both.
    options: list[datetime]
    windows: list[Window]
    refused: list[datetime]


class CancelCard(_Kept):
    """Asks before a call is called off."""

    kind: Literal["cancel"] = "cancel"
    moment_id: UUID


class ThoughtCard(_Kept):
    """A thought that was sent, or one that arrived. It may belong to the other person."""

    kind: Literal["thought"] = "thought"
    thought_id: UUID
    owner_id: UUID


class HelpCard(_Kept):
    """What the agent can do, for anything it can't."""

    kind: Literal["help"] = "help"
    why: WhyHelp


class ReminderCard(_Kept):
    """One reminder: just kept, or due now."""

    kind: Literal["reminder"] = "reminder"
    reminder_id: UUID
    is_due: bool = False
    # Only when they said no time. "Tomorrow at 6" then still makes sense.
    request: Request | None = None


class RemindersCard(_Kept):
    """Everything on their list, as it is now."""

    kind: Literal["reminders"] = "reminders"


class CalendarCard(_Kept):
    """What was in their own calendar when they asked. Asking Google each time the chat loads
    would be slow, and would change what they were told."""

    kind: Literal["calendar"] = "calendar"
    state: Literal["found", "not_connected", "unavailable"]
    start: datetime
    end: datetime
    events: list[CalendarEvent] = []


Card = Annotated[
    WhoCard
    | PlanCard
    | NoTimesCard
    | CallCard
    | MomentCard
    | MoveCard
    | CancelCard
    | ThoughtCard
    | HelpCard
    | ReminderCard
    | RemindersCard
    | CalendarCard,
    Field(discriminator="kind"),
]


@dataclass(frozen=True)
class ChatMessage:
    """One row. The person's messages have words or a voice, and the agent's have a card."""

    owner_id: UUID
    author: Author
    words: str | None = None
    voice_path: str | None = None
    duration_ms: int | None = None
    card: Card | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=now)


class Choice(BaseModel):
    person_id: UUID
    nickname: str


class WhoOut(BaseModel):
    kind: Literal["who"] = "who"
    why: WhyWho
    name_said: str | None
    people: list[Choice]


class PlanOut(BaseModel):
    kind: Literal["plan"] = "plan"
    intent: Intent
    nickname: str
    language: str
    # They have the app, so it reaches their own chat. Otherwise it goes by WhatsApp.
    has_app: bool
    minutes: int | None
    options: list[datetime]
    way: Way
    words_to_send: str | None
    # The note that would go along, and what is said in it.
    voice_url: str | None
    voice_ms: int | None
    voice_words: str | None


class NoTimesOut(BaseModel):
    kind: Literal["no_times"] = "no_times"
    nickname: str


class CallOut(BaseModel):
    kind: Literal["call"] = "call"
    nickname: str
    phone: str | None
    best_time: datetime | None


class MomentOut(BaseModel):
    kind: Literal["moment"] = "moment"
    moment_id: UUID
    # The other person, as this person knows them.
    nickname: str
    is_mine: bool
    has_app: bool
    minutes: int
    way: Way
    # out_of_times: nothing left suits both, and the asker can let the agents look further ahead.
    state: Literal["asking", "agreed", "none_suited", "out_of_times", "cancelled", "over"]
    # The agreed time that was given up, when the call was moved or cancelled.
    moved_from: datetime | None
    round: int
    # Other times were turned down before these.
    is_again: bool
    # Your agent may agree with this person by itself. Never true for the asker.
    agent_may_agree: bool
    options: list[datetime]
    chosen_start: datetime | None
    join_url: str | None
    thought: SeenThought | None
    # For making the WhatsApp link. Only its own sender gets it.
    thought_id: UUID | None


class MoveOut(BaseModel):
    kind: Literal["move"] = "move"
    nickname: str
    # The agreed time. None while they are still being asked.
    start: datetime | None
    options: list[datetime]


class CancelOut(BaseModel):
    kind: Literal["cancel"] = "cancel"
    nickname: str
    has_app: bool
    start: datetime | None


class ThoughtCardOut(BaseModel):
    kind: Literal["thought"] = "thought"
    nickname: str
    is_mine: bool
    has_app: bool
    thought: SeenThought
    thought_id: UUID | None


class HelpOut(BaseModel):
    kind: Literal["help"] = "help"
    why: WhyHelp


class ReminderLine(BaseModel):
    reminder_id: UUID
    what: str
    at: datetime | None
    state: ReminderState


class ReminderOut(ReminderLine):
    kind: Literal["reminder"] = "reminder"
    is_due: bool


class RemindersOut(BaseModel):
    kind: Literal["reminders"] = "reminders"
    reminders: list[ReminderLine]


CardOut = Annotated[
    WhoOut
    | PlanOut
    | NoTimesOut
    | CallOut
    | MomentOut
    | MoveOut
    | CancelOut
    | ThoughtCardOut
    | HelpOut
    | ReminderOut
    | RemindersOut
    | CalendarCard,
    Field(discriminator="kind"),
]


class MessageOut(BaseModel):
    id: UUID
    author: Author
    words: str | None
    voice_url: str | None
    duration_ms: int | None
    card: CardOut | None
    created_at: datetime


class PersonIn(BaseModel):
    person_id: UUID


class YesIn(BaseModel):
    """The words to send. Without them, the voice note from the chat goes instead."""

    words: str | None = None
