from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

Kind = Literal["voice", "photo", "text"]
Side = Literal["me", "them"]
WordsState = Literal["pending", "ready", "partial", "failed"]

MAX_SECONDS = 30
MAX_WORDS = 800


def now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Thought:
    """One row. A guest's reply is a thought too, with from_side "them" and a reply_to."""

    id: UUID
    owner_id: UUID
    person_id: UUID
    kind: Kind
    from_side: Side = "me"
    reply_to: UUID | None = None
    voice_path: str | None = None
    duration_ms: int | None = None
    photo_path: str | None = None
    # What was said or written, exactly, and the same words for the listener.
    words: str | None = None
    words_language: str | None = None
    translation: str | None = None
    listener_language: str | None = None
    read_aloud_path: str | None = None
    words_state: WordsState = "pending"
    # Goes up when the words are redone, so an older job cannot overwrite a newer one.
    revision: int = 1
    sent_at: datetime | None = None
    opened_at: datetime | None = None
    created_at: datetime = field(default_factory=now)
    updated_at: datetime = field(default_factory=now)


class SeenThought(BaseModel):
    """What the person it was sent to may see. No IDs."""

    kind: Kind
    voice_url: str | None
    duration_ms: int | None
    photo_url: str | None
    words: str | None
    words_language: str | None
    translation: str | None
    listener_language: str | None
    read_aloud_url: str | None
    words_state: WordsState


class ThoughtOut(BaseModel):
    id: UUID
    person_id: UUID
    from_side: Side
    reply_to: UUID | None
    kind: Kind
    voice_url: str | None
    duration_ms: int | None
    photo_url: str | None
    words: str | None
    words_language: str | None
    translation: str | None
    listener_language: str | None
    read_aloud_url: str | None
    words_state: WordsState
    # The words failed, or their job was lost, so "try again" will do something.
    can_retry: bool
    sent_at: datetime | None
    opened_at: datetime | None
    created_at: datetime


class WordsIn(BaseModel):
    words: str
