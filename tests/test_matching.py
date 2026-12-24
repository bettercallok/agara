from datetime import UTC, datetime, timedelta

import pytest

from agara.matching import (
    WeeklyHours,
    Window,
    expand_hours,
    fits,
    intersect,
    merge,
    nearby,
    pick,
    starts,
    subtract,
)


def t(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC)


def w(day: int, a: int, b: int) -> Window:
    return Window(t(day, a), t(day, b))


def test_windows_need_a_zone():
    with pytest.raises(ValueError):
        Window(datetime(2026, 12, 1), datetime(2026, 12, 2))


def test_merge_joins_touching_and_drops_empty():
    assert merge([w(1, 10, 12), w(1, 12, 13), w(1, 5, 5), w(1, 9, 11)]) == [w(1, 9, 13)]


def test_intersect_and_subtract():
    assert intersect([w(1, 9, 12), w(1, 14, 18)], [w(1, 11, 15)]) == [w(1, 11, 12), w(1, 14, 15)]
    assert subtract([w(1, 9, 18)], [w(1, 8, 10), w(1, 12, 13), w(1, 12, 14)]) == [w(1, 10, 12), w(1, 14, 18)]
    assert subtract([w(1, 9, 10)], [w(1, 8, 11)]) == []


def test_starts_round_up_and_leave_room():
    window = Window(t(1, 9, 5), t(1, 10))
    assert starts([window], 20) == [t(1, 9, 15), t(1, 9, 30)]
    assert starts([window], 60) == []


def test_pick_spreads_over_days_first():
    assert pick([w(1, 9, 12), w(2, 9, 12)], 20, "UTC") == [t(1, 9), t(1, 10), t(2, 9)]
    assert pick([w(d, 9, 12) for d in range(1, 6)], 20, "UTC") == [t(1, 9), t(2, 9), t(3, 9)]


def test_nearby_prefers_the_closest():
    assert nearby([w(3, 19, 21)], [w(3, 8, 10), w(3, 22, 23), w(8, 9, 10)], 30, limit=1) == [t(3, 22)]


def test_fits_across_a_join_but_not_a_gap():
    assert fits(t(1, 9, 50), 20, [w(1, 9, 10), w(1, 10, 11)])
    assert not fits(t(1, 9, 50), 20, [w(1, 9, 10), w(1, 11, 12)])


def test_weekdays_after_8pm_in_india():
    hours = [WeeklyHours(d, 20 * 60, 24 * 60) for d in range(5)]
    # 4 Dec 2026 is a Friday, so the weekend is skipped.
    found = expand_hours(hours, "Asia/Kolkata", t(4, 0), t(8, 0))
    assert found == [Window(t(4, 14, 30), t(4, 18, 30)), Window(t(7, 14, 30), t(7, 18, 30))]


def test_call_hours_keep_local_time_through_dst():
    # New York leaves DST on 1 Nov 2026, so 8 pm local moves from 00:00 to 01:00 UTC.
    hours = [WeeklyHours(d, 20 * 60, 21 * 60) for d in range(7)]
    start = datetime(2026, 10, 31, 12, tzinfo=UTC)
    found = expand_hours(hours, "America/New_York", start, start + timedelta(days=2))
    assert [x.start.hour for x in found] == [0, 1]
