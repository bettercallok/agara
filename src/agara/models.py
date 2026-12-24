import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
        list[Any]: JSONB,
    }


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def fk(target: str, ondelete: str = "CASCADE", **kw: Any) -> Mapped[Any]:
    return mapped_column(ForeignKey(target, ondelete=ondelete), **kw)


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = pk()
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str]
    name: Mapped[str] = mapped_column(String(80))
    handle: Mapped[str] = mapped_column(String(30), unique=True)
    timezone: Mapped[str] = mapped_column(String(64))
    # users and media point at each other, so this key is added after both tables exist
    photo_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("media.id", ondelete="SET NULL", use_alter=True, name="fk_users_photo_id_media")
    )
    created_at: Mapped[datetime] = mapped_column(default=now)


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    expires_at: Mapped[datetime]


class Media(Base):
    """A photo or voice note. Small by design (2 MB cap)."""

    __tablename__ = "media"
    id: Mapped[uuid.UUID] = pk()
    owner_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    kind: Mapped[str] = mapped_column(String(10))  # photo | voice
    mime: Mapped[str] = mapped_column(String(40))
    data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    created_at: Mapped[datetime] = mapped_column(default=now)


class CallHours(Base):
    """A weekly window, in the user's own time zone, when they are happy to get a call."""

    __tablename__ = "call_hours"
    __table_args__ = (
        CheckConstraint("weekday between 0 and 6", name="weekday"),
        CheckConstraint(
            "start_minute >= 0 and end_minute <= 1440 and start_minute < end_minute", name="minutes"
        ),
    )
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    weekday: Mapped[int]  # Monday = 0
    start_minute: Mapped[int]
    end_minute: Mapped[int]


class CalendarAccount(Base):
    __tablename__ = "calendar_accounts"
    user_id: Mapped[uuid.UUID] = fk("users.id", primary_key=True)
    refresh_token_enc: Mapped[str] = mapped_column(Text)
    calendar_id: Mapped[str | None]  # the separate calendar we created, not the user's own
    needs_reconnect: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=now)


class Agent(Base):
    """A listing in the Atlas."""

    __tablename__ = "agents"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", unique=True)
    visibility: Mapped[str] = mapped_column(String(10), default="private")  # private | contacts


class Permission(Base):
    """`owner` lets `peer` send it one type of task."""

    __tablename__ = "permissions"
    __table_args__ = (UniqueConstraint("owner_agent_id", "peer_agent_id", "task_type"),)
    id: Mapped[uuid.UUID] = pk()
    owner_agent_id: Mapped[uuid.UUID] = fk("agents.id")
    peer_agent_id: Mapped[uuid.UUID] = fk("agents.id", index=True)
    task_type: Mapped[str] = mapped_column(String(40))
    muted: Mapped[bool] = mapped_column(default=False)
    revoked_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=now)


class Person(Base):
    """Someone a user cares about. `agent_id` is set once they are connected on the Atlas."""

    __tablename__ = "people"
    __table_args__ = (UniqueConstraint("owner_id", "agent_id"),)
    id: Mapped[uuid.UUID] = pk()
    owner_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    name: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str | None] = mapped_column(String(20))
    timezone: Mapped[str] = mapped_column(String(64))
    language: Mapped[str] = mapped_column(String(10), default="en")  # en | hi | hinglish
    call_method: Mapped[str] = mapped_column(String(10), default="phone")  # phone | whatsapp | meet
    photo_id: Mapped[uuid.UUID | None] = fk("media.id", "SET NULL")
    agent_id: Mapped[uuid.UUID | None] = fk("agents.id", "SET NULL")
    nudges_paused: Mapped[bool] = mapped_column(default=False)
    nudges_resumed_at: Mapped[datetime | None]  # ignored nudges before this no longer count
    last_talked_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=now)


class Invite(Base):
    __tablename__ = "invites"
    code_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    inviter_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    person_id: Mapped[uuid.UUID] = fk("people.id")
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


OPEN_ASK = ("waiting", "needs_you")


class Ask(Base):
    """The asker's side of an ask."""

    __tablename__ = "asks"
    __table_args__ = (
        # One open ask per person, even if two requests race.
        Index(
            "uq_asks_one_open",
            "person_id",
            unique=True,
            postgresql_where=text("state in ('waiting', 'needs_you')"),
        ),
        Index("ix_asks_state_expires", "state", "expires_at"),
    )
    id: Mapped[uuid.UUID] = pk()
    owner_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    person_id: Mapped[uuid.UUID] = fk("people.id")
    channel: Mapped[str] = mapped_column(String(10))  # agent | link
    # waiting | needs_you | booked | declined | canceled | failed
    state: Mapped[str] = mapped_column(String(10), default="waiting")
    minutes: Mapped[int]
    message: Mapped[str] = mapped_column(Text, default="")
    voice_id: Mapped[uuid.UUID | None] = fk("media.id", "SET NULL")
    method: Mapped[str] = mapped_column(String(10))
    windows: Mapped[list[Any]]  # what the asker offered
    options: Mapped[list[Any]] = mapped_column(default=list)  # starts shown on the link page
    # Times for the asker to approve. by_person: the other person already said yes to them.
    proposal: Mapped[dict[str, Any] | None]
    reply_text: Mapped[str | None] = mapped_column(Text)  # the other person's own words
    replies: Mapped[int] = mapped_column(default=0)  # AI-read replies on the link page
    task_id: Mapped[str | None] = mapped_column(String(64))
    setup: Mapped[dict[str, Any] | None]  # the calendar event made for the agreed time
    chosen_start: Mapped[datetime | None]
    reminded_at: Mapped[datetime | None]
    synced_at: Mapped[datetime] = mapped_column(default=now)
    expires_at: Mapped[datetime]
    created_at: Mapped[datetime] = mapped_column(default=now)


class InboundAsk(Base):
    """The receiving side of an ask. This row is the A2A task."""

    __tablename__ = "inbound_asks"
    __table_args__ = (
        UniqueConstraint("from_agent_id", "message_id"),
        Index("ix_inbound_state_expires", "state", "expires_at"),
    )
    id: Mapped[uuid.UUID] = pk()
    context_id: Mapped[str] = mapped_column(String(64))
    message_id: Mapped[str] = mapped_column(String(64))
    owner_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    from_agent_id: Mapped[uuid.UUID] = fk("agents.id")
    # A2A state: input_required | working | completed | rejected | canceled | failed
    state: Mapped[str] = mapped_column(String(20))
    # Who has to act while input is required: person | peer
    waiting_on: Mapped[str] = mapped_column(String(10), default="person")
    minutes: Mapped[int]
    message: Mapped[str] = mapped_column(Text, default="")
    voice_id: Mapped[uuid.UUID | None] = fk("media.id", "SET NULL")
    windows: Mapped[list[Any]]  # what the asker's agent offered
    options: Mapped[list[Any]] = mapped_column(default=list)
    payload: Mapped[dict[str, Any] | None]  # data part of the current task status
    agreed: Mapped[list[Any]] = mapped_column(default=list)  # starts this person said yes to
    muted: Mapped[bool] = mapped_column(default=False)
    push_url: Mapped[str | None] = mapped_column(Text)
    push_token: Mapped[str | None] = mapped_column(Text)
    reminded_at: Mapped[datetime | None]
    expires_at: Mapped[datetime]
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)


class Call(Base):
    """A booked call as one person sees it. Each side has its own row."""

    __tablename__ = "calls"
    id: Mapped[uuid.UUID] = pk()
    owner_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    person_id: Mapped[uuid.UUID] = fk("people.id")
    ask_id: Mapped[uuid.UUID | None] = fk("asks.id", "SET NULL", unique=True)
    inbound_ask_id: Mapped[uuid.UUID | None] = fk("inbound_asks.id", "SET NULL", unique=True)
    starts_at: Mapped[datetime] = mapped_column(index=True)
    minutes: Mapped[int]
    method: Mapped[str] = mapped_column(String(10))
    join_url: Mapped[str | None] = mapped_column(Text)
    outcome_asked_at: Mapped[datetime | None]
    talked: Mapped[bool | None]  # "Did you two get to talk?"


class Note(Base):
    """Private to its writer. Encrypted at rest."""

    __tablename__ = "notes"
    id: Mapped[uuid.UUID] = pk()
    owner_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    person_id: Mapped[uuid.UUID] = fk("people.id", index=True)
    call_id: Mapped[uuid.UUID | None] = fk("calls.id", "SET NULL", unique=True)
    text_enc: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=now)


class Nudge(Base):
    __tablename__ = "nudges"
    __table_args__ = (Index("ix_nudges_state_due", "state", "due_at"),)
    id: Mapped[uuid.UUID] = pk()
    owner_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    person_id: Mapped[uuid.UUID] = fk("people.id", index=True)
    note_id: Mapped[uuid.UUID] = fk("notes.id", unique=True)
    text_enc: Mapped[str] = mapped_column(Text)
    due_at: Mapped[datetime]
    state: Mapped[str] = mapped_column(String(10), default="pending")  # pending|shown|acted|ignored
    shown_at: Mapped[datetime | None]


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[uuid.UUID] = pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    kind: Mapped[str] = mapped_column(String(30))
    text: Mapped[str] = mapped_column(Text)
    ref_id: Mapped[uuid.UUID | None]
    created_at: Mapped[datetime] = mapped_column(default=now)
    read_at: Mapped[datetime | None]
