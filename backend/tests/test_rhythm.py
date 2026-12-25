from datetime import timedelta
from uuid import UUID

from app.core.rhythm import PersonRhythm, Rhythm, is_due, nudge_cooldown_ok, priority

P1 = UUID("00000000-0000-0000-0000-000000000011")


def _p(rhythm, last_talked=None, last_nudged=None):
    return PersonRhythm(
        person_id=P1, name="Mom", rhythm=rhythm,
        last_talked=last_talked, last_nudged=last_nudged,
    )


def test_is_due_when_never_talked(today_10am):
    assert is_due(_p(Rhythm.weekly), today_10am) is True


def test_is_due_only_after_gap(today_10am):
    weekly = Rhythm.weekly  # 7 days
    talked_yesterday = today_10am - timedelta(days=1)
    talked_last_week = today_10am - timedelta(days=8)
    assert is_due(_p(weekly, last_talked=talked_yesterday), today_10am) is False
    assert is_due(_p(weekly, last_talked=talked_last_week), today_10am) is True


def test_cooldown_blocks_second_nudge_same_day(today_10am):
    person = _p(Rhythm.daily, last_nudged=today_10am - timedelta(hours=2))
    assert nudge_cooldown_ok(person, today_10am) is False
    yesterday = today_10am - timedelta(days=1)
    person2 = _p(Rhythm.daily, last_nudged=yesterday)
    assert nudge_cooldown_ok(person2, today_10am) is True


def test_priority_higher_for_more_overdue(today_10am):
    far = _p(Rhythm.weekly, last_talked=today_10am - timedelta(days=30))
    recent = _p(Rhythm.weekly, last_talked=today_10am - timedelta(days=5))
    assert priority(far, today_10am) > priority(recent, today_10am)


def test_priority_infinite_when_never_talked(today_10am):
    assert priority(_p(Rhythm.weekly), today_10am) == float("inf")
