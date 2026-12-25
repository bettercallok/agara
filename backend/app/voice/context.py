"""What the voice half needs from the rest of the app, in one place.

People and profiles belong to other features, so they are reached through `Directory`. The
signed-in user comes from the shared login through `signed_in_user`. See docs/voice-guest.md.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Annotated, Protocol
from uuid import UUID

from fastapi import Depends, HTTPException, Request

from .files import Files
from .pipeline import Speech
from .sarvam import Gender
from .settings import VoiceSettings

if TYPE_CHECKING:
    from app.features.guest.attempts import WrongGuesses
    from app.features.guest.queries import GuestLinkStore
    from app.features.thoughts.models import Thought
    from app.features.thoughts.queries import ThoughtStore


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


@dataclass(frozen=True)
class Profile:
    """The signed-in user, as a guest may see them."""

    name: str
    language: str
    photo_url: str | None = None
    gender: Gender | None = None
    # With its country code. A guest sees it only on links where the user chose to share it.
    phone: str | None = None


class Directory(Protocol):
    async def person(self, owner_id: UUID, person_id: UUID) -> Person | None:
        """The person, only if they are in this owner's circle."""

    async def people(self, owner_id: UUID) -> list[Person]: ...

    async def profile(self, owner_id: UUID) -> Profile: ...


ReplyHook = Callable[["Thought"], Awaitable[None]]


@dataclass
class VoiceContext:
    settings: VoiceSettings
    speech: Speech | None
    files: Files
    thoughts: "ThoughtStore"
    guest_links: "GuestLinkStore"
    wrong_guesses: "WrongGuesses"
    directory: Directory
    # Called once a guest's reply has its written words, for example to read a time from it.
    on_reply: list[ReplyHook] = field(default_factory=list)


def get_context(request: Request) -> VoiceContext:
    return request.app.state.voice


async def signed_in_user() -> UUID:
    """Replaced by the shared login in `install_voice`. Refuses everyone until then."""
    raise HTTPException(401, "Please sign in first.")


Context = Annotated[VoiceContext, Depends(get_context)]
Owner = Annotated[UUID, Depends(signed_in_user)]
