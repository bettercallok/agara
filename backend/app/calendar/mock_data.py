"""
Deterministic mock freebusy so the whole nudge loop runs without Google.

Pattern: every day is free 9am-1pm, busy 1pm-2:30pm, free 2:30pm-6:30pm,
busy 6:30pm-8pm, free 8pm-10pm. Quiet hours 10pm-8am are not returned as free.
"""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.calendar.slots import FreeBusy, FreeSlot


def _mk(d: datetime, start: time, end: time, tz: ZoneInfo) -> FreeSlot:
    return FreeSlot(
        start=datetime.combine(d.date(), start, tzinfo=tz),
        end=datetime.combine(d.date(), end, tzinfo=tz),
    )


def mock_freebusy(from_: datetime, to: datetime, tz: ZoneInfo) -> FreeBusy:
    assert from_.tzinfo is not None and to.tzinfo is not None
    slots: list[FreeSlot] = []
    cursor = from_
    while cursor.date() <= to.date():
        day_slots = [
            _mk(cursor, time(9, 0), time(13, 0), tz),
            _mk(cursor, time(14, 30), time(18, 30), tz),
            _mk(cursor, time(20, 0), time(22, 0), tz),
        ]
        for s in day_slots:
            if s.end <= from_ or s.start >= to:
                continue
            slots.append(
                FreeSlot(
                    start=max(s.start, from_),
                    end=min(s.end, to),
                )
            )
        cursor = cursor + timedelta(days=1)
    return FreeBusy(**{"from": from_, "to": to, "slots": slots})
