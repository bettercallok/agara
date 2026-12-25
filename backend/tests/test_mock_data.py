from datetime import datetime, timedelta

from app.calendar.mock_data import mock_freebusy


def test_mock_returns_slots_inside_window(tz):
    from_ = datetime(2026, 12, 25, 0, 0, tzinfo=tz)
    to = from_ + timedelta(days=1)
    fb = mock_freebusy(from_, to, tz)
    assert fb.slots, "mock should return at least one slot"
    for s in fb.slots:
        assert s.start >= from_
        assert s.end <= to


def test_mock_excludes_quiet_hours(tz):
    from_ = datetime(2026, 12, 25, 0, 0, tzinfo=tz)
    to = from_ + timedelta(days=1)
    fb = mock_freebusy(from_, to, tz)
    # Quiet hours 22-8 — nothing should be free at 3am or 11pm.
    assert fb.has_free_at(datetime(2026, 12, 25, 3, 0, tzinfo=tz)) is False
    assert fb.has_free_at(datetime(2026, 12, 25, 23, 0, tzinfo=tz)) is False
    # But 10am and 9pm should be free.
    assert fb.has_free_at(datetime(2026, 12, 25, 10, 0, tzinfo=tz)) is True
    assert fb.has_free_at(datetime(2026, 12, 25, 21, 0, tzinfo=tz)) is True


def test_mock_is_deterministic(tz):
    from_ = datetime(2026, 12, 25, 0, 0, tzinfo=tz)
    to = from_ + timedelta(days=2)
    a = mock_freebusy(from_, to, tz)
    b = mock_freebusy(from_, to, tz)
    assert [(s.start, s.end) for s in a.slots] == [(s.start, s.end) for s in b.slots]
