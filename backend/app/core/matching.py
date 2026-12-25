"""
Slot arithmetic.

Used by:
- the nudge job (one person's free slots)
- Vaishnavi's A2A plan flow (intersect two people's free windows)
"""
from datetime import datetime, timedelta

from app.calendar.slots import FreeSlot


def intersect(a: list[FreeSlot], b: list[FreeSlot]) -> list[FreeSlot]:
    """Return slots that are free in BOTH a and b.

    Both inputs must be sorted by start. O(n+m).
    """
    i = j = 0
    out: list[FreeSlot] = []
    while i < len(a) and j < len(b):
        s = max(a[i].start, b[j].start)
        e = min(a[i].end, b[j].end)
        if s < e:
            out.append(FreeSlot(start=s, end=e))
        # advance whichever ended first
        if a[i].end < b[j].end:
            i += 1
        else:
            j += 1
    return out


def clip(slots: list[FreeSlot], window_start: datetime, window_end: datetime) -> list[FreeSlot]:
    out: list[FreeSlot] = []
    for s in slots:
        if s.end <= window_start or s.start >= window_end:
            continue
        out.append(
            FreeSlot(
                start=max(s.start, window_start),
                end=min(s.end, window_end),
            )
        )
    return out


def filter_min_length(slots: list[FreeSlot], min_minutes: int) -> list[FreeSlot]:
    return [s for s in slots if (s.end - s.start) >= timedelta(minutes=min_minutes)]


def contains_now(slots: list[FreeSlot], moment: datetime) -> FreeSlot | None:
    for s in slots:
        if s.contains(moment):
            return s
    return None
