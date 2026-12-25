from datetime import datetime, time

from app.calendar.slots import FreeBusy, FreeSlot


def _slot(tz, h1, h2):
    return FreeSlot(
        start=datetime(2026, 12, 25, h1, 0, tzinfo=tz),
        end=datetime(2026, 12, 25, h2, 0, tzinfo=tz),
    )


def test_slot_contains_and_minutes(tz):
    s = _slot(tz, 9, 11)
    assert s.minutes == 120
    assert s.contains(datetime(2026, 12, 25, 10, 0, tzinfo=tz)) is True
    assert s.contains(datetime(2026, 12, 25, 11, 0, tzinfo=tz)) is False  # exclusive end
    assert s.contains(datetime(2026, 12, 25, 8, 59, tzinfo=tz)) is False


def test_freebusy_has_free_at_and_next(tz):
    fb = FreeBusy(
        **{
            "from": datetime(2026, 12, 25, 0, 0, tzinfo=tz),
            "to": datetime(2026, 12, 26, 0, 0, tzinfo=tz),
            "slots": [_slot(tz, 9, 13), _slot(tz, 15, 18)],
        }
    )
    assert fb.has_free_at(datetime(2026, 12, 25, 10, 0, tzinfo=tz)) is True
    assert fb.has_free_at(datetime(2026, 12, 25, 14, 0, tzinfo=tz)) is False

    nxt = fb.next_slot_after(datetime(2026, 12, 25, 14, 0, tzinfo=tz))
    assert nxt is not None and nxt.start.hour == 15
