"""Unit tests for the Calendars protocol — Mock impl + pure helpers."""
from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from app.calendar.calendars import (
    MockCalendars, NoCalendars, _subtract_busy,
)
from app.features.moments.models import Moment, Window

TZ = ZoneInfo("Asia/Kolkata")


def _w(h1, h2) -> Window:
    return Window(
        start=datetime(2026, 12, 25, h1, 0, tzinfo=TZ),
        end=datetime(2026, 12, 25, h2, 0, tzinfo=TZ),
    )


def _moment(chosen_start: datetime | None = None) -> Moment:
    now = datetime(2026, 12, 25, 10, 0, tzinfo=TZ)
    return Moment(
        asker_id=uuid4(),
        person_id=uuid4(),
        minutes=30,
        way="meet",
        windows=[_w(10, 12)],
        options=[now],
        expires_at=now + timedelta(days=1),
        chosen_start=chosen_start,
    )


# -- NoCalendars returns everything unchanged --------------------------------
@pytest.mark.asyncio
async def test_no_calendars_returns_windows_unchanged():
    cal = NoCalendars()
    windows = [_w(10, 12), _w(14, 16)]
    out = await cal.free(uuid4(), windows)
    assert out == windows


@pytest.mark.asyncio
async def test_no_calendars_book_returns_none():
    cal = NoCalendars()
    assert await cal.book(_moment(datetime(2026, 12, 25, 10, 0, tzinfo=TZ))) is None


# -- MockCalendars intersects with the deterministic mock pattern ------------
@pytest.mark.asyncio
async def test_mock_calendars_free_intersects_with_mock_pattern():
    # Mock pattern: free 9-13, 14:30-18:30, 20-22.
    cal = MockCalendars()
    windows = [_w(10, 15)]  # spans a busy slot (13-14:30)
    out = await cal.free(uuid4(), windows)
    # Should split into 10-13 and 14:30-15 (the free parts of 10-15).
    expected = [
        Window(
            start=datetime(2026, 12, 25, 10, 0, tzinfo=TZ),
            end=datetime(2026, 12, 25, 13, 0, tzinfo=TZ),
        ),
        Window(
            start=datetime(2026, 12, 25, 14, 30, tzinfo=TZ),
            end=datetime(2026, 12, 25, 15, 0, tzinfo=TZ),
        ),
    ]
    assert out == expected


@pytest.mark.asyncio
async def test_mock_calendars_returns_empty_when_entirely_busy():
    cal = MockCalendars()
    # 13:00-14:30 is busy in the mock.
    out = await cal.free(
        uuid4(),
        [Window(
            start=datetime(2026, 12, 25, 13, 15, tzinfo=TZ),
            end=datetime(2026, 12, 25, 14, 15, tzinfo=TZ),
        )],
    )
    assert out == []


# -- _subtract_busy pure helper ----------------------------------------------
def test_subtract_busy_no_overlap_returns_unchanged():
    windows = [_w(10, 12)]
    busy = [_w(14, 16)]
    assert _subtract_busy(windows, busy) == windows


def test_subtract_busy_splits_window_around_middle_busy():
    windows = [_w(10, 16)]
    busy = [_w(12, 14)]
    out = _subtract_busy(windows, busy)
    assert out == [_w(10, 12), _w(14, 16)]


def test_subtract_busy_entirely_consumed_returns_empty():
    assert _subtract_busy([_w(10, 11)], [_w(9, 12)]) == []


def test_subtract_busy_partial_overlap_at_start():
    out = _subtract_busy([_w(10, 14)], [_w(9, 11)])
    assert out == [_w(11, 14)]


def test_subtract_busy_partial_overlap_at_end():
    out = _subtract_busy([_w(10, 14)], [_w(13, 15)])
    assert out == [_w(10, 13)]
