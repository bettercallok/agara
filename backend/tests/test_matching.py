from datetime import datetime

from app.calendar.slots import FreeSlot
from app.core.matching import clip, contains_now, filter_min_length, intersect


def _slot(tz, h1, h2):
    return FreeSlot(
        start=datetime(2026, 12, 25, h1, 0, tzinfo=tz),
        end=datetime(2026, 12, 25, h2, 0, tzinfo=tz),
    )


def test_intersect_two_overlapping(tz):
    a = [_slot(tz, 9, 13), _slot(tz, 15, 18)]
    b = [_slot(tz, 10, 11), _slot(tz, 16, 20)]
    out = intersect(a, b)
    assert [(s.start.hour, s.end.hour) for s in out] == [(10, 11), (16, 18)]


def test_intersect_disjoint_returns_empty(tz):
    a = [_slot(tz, 9, 10)]
    b = [_slot(tz, 11, 12)]
    assert intersect(a, b) == []


def test_clip_trims_endpoints(tz):
    a = [_slot(tz, 9, 13)]
    out = clip(
        a,
        datetime(2026, 12, 25, 10, 0, tzinfo=tz),
        datetime(2026, 12, 25, 12, 0, tzinfo=tz),
    )
    assert len(out) == 1
    assert out[0].start.hour == 10 and out[0].end.hour == 12


def test_filter_min_length(tz):
    a = [_slot(tz, 9, 10), _slot(tz, 12, 15)]
    out = filter_min_length(a, 90)
    assert len(out) == 1 and out[0].start.hour == 12


def test_contains_now(tz):
    a = [_slot(tz, 9, 13), _slot(tz, 15, 18)]
    assert contains_now(a, datetime(2026, 12, 25, 10, 0, tzinfo=tz)).start.hour == 9
    assert contains_now(a, datetime(2026, 12, 25, 14, 0, tzinfo=tz)) is None
