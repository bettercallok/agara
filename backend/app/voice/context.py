"""What the voice half needs from the rest of the app, in one place.

People and profiles belong to other features, so they are reached through `Directory`. The
signed-in user comes from the shared login through `signed_in_user`. See docs/voice-guest.md.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import time, tzinfo
from typing import TYPE_CHECKING, Annotated, Protocol
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import Depends, HTTPException, Request

from .files import Files
from .pipeline import Speech
from .sarvam import Gender
from .settings import VoiceSettings

if TYPE_CHECKING:
    from app.agent.understand import Reader
    from app.calendar.events import CalendarEvent
    from app.features.chat.queries import ChatStore
    from app.features.guest.attempts import WrongGuesses
    from app.features.guest.queries import GuestLinkStore
    from app.features.moments.allowed import AllowedStore
    from app.features.moments.models import Moment, Window
    from app.features.moments.queries import MomentStore
    from app.features.reminders.store import ReminderStore
    from app.features.thoughts.models import Thought
    from app.features.thoughts.queries import ThoughtStore

INDIA = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class Person:
    """Someone in the owner's circle."""

    id: UUID
    nickname: str
    language: str
    # As the person set it, and never guessed from a name. Without it, Mayura picks one.
    gender: Gender | None = None
    # Their WhatsApp number with its country code, if known. Links then open on their chat.
    whatsapp_phone: str | None = None
    # Their account, once both have agreed to be linked. Requests then go to their own chat.
    user_id: UUID | None = None
    # False for someone with a basic phone. They are called, and never sent a link.
    has_whatsapp: bool = True
    # The number to call, if it isn't the WhatsApp one.
    phone: str | None = None
    time_zone: tzinfo = INDIA


@dataclass(frozen=True)
class Profile:
    """The signed-in user, as a guest may see them."""

    name: str
    language: str
    photo_url: str | None = None
    gender: Gender | None = None
    # With its country code. A guest sees it only on links where the user chose to share it.
    phone: str | None = None
    time_zone: tzinfo = INDIA
    # From and until when their agent leaves them alone. It may pass midnight.
    quiet_hours: tuple[time, time] | None = None


class Directory(Protocol):
    async def person(self, owner_id: UUID, person_id: UUID) -> Person | None:
        """The person, only if they are in this owner's circle."""

    async def people(self, owner_id: UUID) -> list[Person]: ...

    async def profile(self, owner_id: UUID) -> Profile: ...


class Calendars(Protocol):
    """Both people's calendars. Nobody learns what the other person is busy with."""

    async def free(self, user_id: UUID, windows: "list[Window]") -> "list[Window]":
        """The parts of these windows when the user is free. All of them, for someone who has not
        connected a calendar."""

    async def book(self, moment: "Moment") -> str | None:
        """Add an agreed moment to the calendars. Returns its Meet link, if it has one."""

    async def cancel(self, moment: "Moment") -> None:
        """Take a booked moment out of the calendars again. `moment` is as it was when booked."""

    async def events(self, user_id: UUID, span: "Window") -> "list[CalendarEvent] | None":
        """What is in this person's own calendar, and only ever shown to them. None if they have
        not connected one."""


class NoCalendars:
    """Until a calendar is connected: everyone is free, and people paste a link themselves."""

    async def free(self, user_id, windows):
        return windows

    async def book(self, moment):
        return None

    async def cancel(self, moment):
        return None

    async def events(self, user_id, span):
        return None


ReplyHook = Callable[["Thought"], Awaitable[None]]
AskHook = Callable[["Moment"], Awaitable[None]]


@dataclass
class VoiceContext:
    settings: VoiceSettings
    speech: Speech | None
    # Understands sentences in the chat. None without a Sarvam key, and people then tap a name.
    reader: "Reader | None"
    files: Files
    thoughts: "ThoughtStore"
    guest_links: "GuestLinkStore"
    wrong_guesses: "WrongGuesses"
    moments: "MomentStore"
    # Whose requests a person's agent may agree to by itself.
    allowed: "AllowedStore"
    chat: "ChatStore"
    reminders: "ReminderStore"
    directory: Directory
    calendars: Calendars = field(default_factory=NoCalendars)
    # Called once a guest's reply has its written words, for example to read a time from it.
    on_reply: list[ReplyHook] = field(default_factory=list)
    # Called once someone with the app has been asked, so that their agent can answer for them.
    on_ask: list[AskHook] = field(default_factory=list)


def get_context(request: Request) -> VoiceContext:
    return request.app.state.voice


async def signed_in_user() -> UUID:
    """Replaced by the shared login in `install_voice`. Refuses everyone until then."""
    raise HTTPException(401, "Please sign in first.")


Context = Annotated[VoiceContext, Depends(get_context)]
Owner = Annotated[UUID, Depends(signed_in_user)]
