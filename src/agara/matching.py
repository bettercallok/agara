"""Time matching. Pure functions on UTC windows: no AI, no database, no network."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

STEP = timedelta(minutes=15)


@dataclass(frozen=True, order=True)
class Window:
    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError("windows need a time zone")
        object.__setattr__(self, "start", self.start.astimezone(UTC))
        object.__setattr__(self, "end", self.end.astimezone(UTC))

    def to_json(self) -> dict[str, str]:
        return {"start": self.start.isoformat(), "end": self.end.isoformat()}

    @classmethod
    def from_json(cls, d: dict[str, str]) -> "Window":
        return cls(datetime.fromisoformat(d["start"]), datetime.fromisoformat(d["end"]))


@dataclass(frozen=True)
class WeeklyHours:
    weekday: int  # Monday = 0
    start_minute: int
    end_minute: int


def merge(windows: Iterable[Window]) -> list[Window]:
    out: list[Window] = []
    for w in sorted(windows):
        if w.end <= w.start:
            continue
        if out and w.start <= out[-1].end:
            out[-1] = Window(out[-1].start, max(out[-1].end, w.end))
        else:
            out.append(w)
    return out


def intersect(a: Iterable[Window], b: Iterable[Window]) -> list[Window]:
    left, right = merge(a), merge(b)
    out, i, j = [], 0, 0
    while i < len(left) and j < len(right):
        start, end = max(left[i].start, right[j].start), min(left[i].end, right[j].end)
        if start < end:
            out.append(Window(start, end))
        if left[i].end < right[j].end:
            i += 1
        else:
            j += 1
    return out


def subtract(windows: Iterable[Window], busy: Iterable[Window]) -> list[Window]:
    blocks = merge(busy)
    out = []
    for w in merge(windows):
        at = w.start
        for b in blocks:
            if b.end <= at:
                continue
            if b.start >= w.end:
                break
            if b.start > at:
                out.append(Window(at, b.start))
            at = max(at, b.end)
        if at < w.end:
            out.append(Window(at, w.end))
    return out


def expand_hours(hours: Iterable[WeeklyHours], tz: str, start: datetime, end: datetime) -> list[Window]:
    """Turn "weekdays after 8 pm" into real windows between start and end, through DST changes."""
    zone, rules = ZoneInfo(tz), list(hours)
    out = []
    day = start.astimezone(zone).date() - timedelta(days=1)
    last = end.astimezone(zone).date()
    while day <= last:
        for h in rules:
            if h.weekday == day.weekday():
                out.append(Window(_local(day, h.start_minute, zone), _local(day, h.end_minute, zone)))
        day += timedelta(days=1)
    return intersect(out, [Window(start, end)])


def _local(day, minute: int, zone: ZoneInfo) -> datetime:
    if minute == 1440:
        return datetime.combine(day + timedelta(days=1), time(0), zone)
    return datetime.combine(day, time(minute // 60, minute % 60), zone)


def starts(windows: Iterable[Window], minutes: int) -> list[datetime]:
    """Every quarter-hour start with room for the whole call."""
    length, out = timedelta(minutes=minutes), []
    for w in merge(windows):
        at = _round_up(w.start)
        while at + length <= w.end:
            out.append(at)
            at += STEP
    return out


def _round_up(t: datetime) -> datetime:
    past = timedelta(minutes=t.minute % 15, seconds=t.second, microseconds=t.microsecond)
    return t if not past else t + STEP - past


def pick(windows: Iterable[Window], minutes: int, tz: str, limit: int = 3) -> list[datetime]:
    """Up to `limit` starts: the first on each day, then others at least an hour apart."""
    zone, candidates = ZoneInfo(tz), starts(windows, minutes)
    chosen: list[datetime] = []
    days = set()
    for s in candidates:
        if len(chosen) < limit and (day := s.astimezone(zone).date()) not in days:
            days.add(day)
            chosen.append(s)
    for s in candidates:
        if len(chosen) < limit and _apart(s, chosen):
            chosen.append(s)
    return sorted(chosen)


def nearby(wanted: Iterable[Window], free: Iterable[Window], minutes: int, limit: int = 3) -> list[datetime]:
    """The free starts closest to what was asked for, when nothing asked for fits."""
    targets = merge(wanted)

    def distance(s: datetime) -> timedelta:
        return min((max(w.start - s, s - w.end, timedelta(0)) for w in targets), default=timedelta(0))

    chosen: list[datetime] = []
    for s in sorted(starts(free, minutes), key=lambda s: (distance(s), s)):
        if len(chosen) < limit and _apart(s, chosen):
            chosen.append(s)
    return sorted(chosen)


def _apart(s: datetime, chosen: list[datetime]) -> bool:
    return all(abs(s - c) >= timedelta(hours=1) for c in chosen)


def fits(start: datetime, minutes: int, windows: Iterable[Window]) -> bool:
    end = start + timedelta(minutes=minutes)
    return any(w.start <= start and end <= w.end for w in merge(windows))
