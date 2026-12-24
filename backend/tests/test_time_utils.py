from datetime import datetime

from app.core.time_utils import day_bounds, floor_to_quarter, is_quiet


def test_quiet_hours_wrap_midnight(tz):
    # 22 -> 8: 11pm is quiet, 2am is quiet, 10am is not.
    assert is_quiet(datetime(2026, 12, 25, 23, 0, tzinfo=tz), 22, 8) is True
    assert is_quiet(datetime(2026, 12, 25, 2, 0, tzinfo=tz), 22, 8) is True
    assert is_quiet(datetime(2026, 12, 25, 10, 0, tzinfo=tz), 22, 8) is False


def test_quiet_hours_same_day(tz):
    # 13 -> 14: busy only in that one-hour slot.
    assert is_quiet(datetime(2026, 12, 25, 13, 30, tzinfo=tz), 13, 14) is True
    assert is_quiet(datetime(2026, 12, 25, 14, 30, tzinfo=tz), 13, 14) is False


def test_floor_to_quarter(tz):
    m = datetime(2026, 12, 25, 10, 37, 42, 123, tzinfo=tz)
    assert floor_to_quarter(m) == datetime(2026, 12, 25, 10, 30, tzinfo=tz)


def test_day_bounds(today_10am):
    start, end = day_bounds(today_10am)
    assert start.hour == 0 and start.minute == 0
    assert end.day == start.day + 1
    assert start.tzinfo == today_10am.tzinfo
