"""The request to talk that everyone builds on: the chat, the two agents, the guest page and
the calendar. The names follow the technical spec."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID, uuid4

# looking: nobody has been asked yet. asking: the other person has the times on offer.
# suggesting: no time is left that suits both, and the asker can let the agents look further ahead.
# The last three are final.
State = Literal["looking", "asking", "suggesting", "agreed", "closed", "withdrawn"]
Way = Literal["meet", "phone"]

MAX_OPTIONS = 3
LONGEST = timedelta(minutes=240)


def now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Window:
    """A stretch of time. Both ends know their time zone."""

    start: datetime
    end: datetime


@dataclass(frozen=True)
class Moment:
    asker_id: UUID
    person_id: UUID
    minutes: int
    way: Way
    windows: list[Window]
    options: list[datetime]
    expires_at: datetime
    # The other person's account. None when they don't use the app.
    other_id: UUID | None = None
    # What the asker said, sent along with the question.
    thought_id: UUID | None = None
    state: State = "asking"
    chosen_start: datetime | None = None
    join_url: str | None = None
    # Goes up each time the agents offer new times, so an old screen can't turn down newer ones.
    round: int = 1
    # Every time that was offered and turned down.
    refused: list[datetime] = field(default_factory=list)
    # The agreed time that was given up, once the call is moved or cancelled.
    moved_from: datetime | None = None
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=now)
    updated_at: datetime = field(default_factory=now)

    @property
    def is_open(self) -> bool:
        return self.state in ("asking", "suggesting") and self.expires_at > now()

    @property
    def options_left(self) -> list[datetime]:
        """The times on offer that have not passed."""
        return [start for start in self.options if start > now()]

    def slot(self, start: datetime) -> Window:
        return Window(start, start + timedelta(minutes=self.minutes))


def without(windows: list[Window], taken: list[Window]) -> list[Window]:
    """What is left of `windows` once the taken times are cut out."""
    for busy in taken:
        pieces = [
            piece
            for window in windows
            for piece in (
                Window(window.start, min(window.end, busy.start)),
                Window(max(window.start, busy.end), window.end),
            )
        ]
        windows = [piece for piece in pieces if piece.start < piece.end]
    return windows


def overlap(one: list[Window], other: list[Window]) -> list[Window]:
    """The time that is in both."""
    both = (Window(max(a.start, b.start), min(a.end, b.end)) for a in one for b in other)
    return [window for window in both if window.start < window.end]


def expiry_of(options: list[datetime]) -> datetime:
    """A day after the last time on offer, so a page opened late can still explain itself."""
    return max(options) + timedelta(days=1)
