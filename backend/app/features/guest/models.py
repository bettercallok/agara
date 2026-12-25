from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from pydantic import BaseModel

from app.features.thoughts.models import Kind, WordsState, now


@dataclass(frozen=True)
class GuestLink:
    """Opens one thought, and nothing else. The token itself is never stored."""

    token_hash: str
    owner_id: UUID
    thought_id: UUID
    expires_at: datetime
    revoked_at: datetime | None = None
    # The guest may see the sender's number and call them.
    share_phone: bool = False
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=now)


class ShareOut(BaseModel):
    url: str
    message: str
    whatsapp_url: str
    # WhatsApp opens on this person's chat, so there is nobody to pick.
    opens_chat: bool
    expires_at: datetime
    # The sender's own number, if they have one they could share.
    my_phone: str | None


class LinkIn(BaseModel):
    share_phone: bool


class GuestThought(BaseModel):
    """All a guest can see. No IDs, and no other thoughts."""

    from_name: str
    from_photo_url: str | None
    # Only when the sender chose to share it on this link.
    from_phone: str | None
    nickname: str
    listener_language: str
    kind: Kind
    voice_url: str | None
    duration_ms: int | None
    photo_url: str | None
    words: str | None
    words_language: str | None
    translation: str | None
    read_aloud_url: str | None
    words_state: WordsState
    sent_at: datetime
    replied: bool


class ReplyOut(BaseModel):
    received: bool = True
