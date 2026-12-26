from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.agent.times import When, span_of, time_to_remind, times_to_offer, windows_for
from app.features.moments.models import Window, without

INDIA = ZoneInfo("Asia/Kolkata")
# A Friday, at 6 in the evening.
NOW = datetime(2026, 12, 25, 18, 0, tzinfo=INDIA)


def offered(when: When, minutes=20, now=NOW, zones=(INDIA,)) -> list[str]:
    times = times_to_offer(windows_for(when, minutes, now), minutes, zones)
    return [f"{start:%a %d %H:%M}" for start in times]


@pytest.mark.parametrize(
    "when, times",
    [
        (When("sunday", part="evening"), ["Sun 27 17:00", "Sun 27 19:00", "Sun 27 20:00"]),
        (When("tomorrow", at=time(19, 15)), ["Sat 26 19:15"]),
        (When("weekend", part="morning"), ["Sat 26 10:00", "Sat 26 11:00", "Sun 27 11:00"]),
        # Two days are left in this week, and today only after half an hour's notice.
        (When("this_week"), ["Fri 25 19:00", "Sat 26 19:00", "Sun 27 19:00"]),
        (When("next_week"), ["Mon 28 19:00", "Tue 29 19:00", "Wed 30 19:00"]),
        # "Friday", said on a Friday, is today or a week from now.
        (When("friday", part="evening"), ["Fri 25 19:00", "Fri 25 20:00", "Fri 01 19:00"]),
        (When("today", after=time(20)), ["Fri 25 20:00", "Fri 25 21:00"]),
        (When("tomorrow", before=time(9)), ["Sat 26 08:00"]),
        (When("tomorrow", part="evening", before=time(18)), ["Sat 26 17:00"]),
        (When(on=date(2027, 1, 3), part="night"), ["Sun 03 20:00", "Sun 03 21:00"]),
    ],
)
def test_words_become_real_times(when, times):
    assert offered(when) == times


@pytest.mark.parametrize(
    "now, minutes, first",
    [
        # With half an hour's notice, 20:30 is too soon, and a call at 21:00 would end too late.
        (time(20, 4, 10, 269297), 20, "Fri 25 20:35:00"),
        (time(20, 10), 20, "Fri 25 20:40:00"),
        (time(20, 16, 30), 12, "Fri 25 20:47:00"),
    ],
)
def test_late_in_the_evening_the_time_is_still_a_round_one(now, minutes, first):
    late = datetime.combine(NOW.date(), now, INDIA)
    start = times_to_offer(windows_for(When("today"), minutes, late), minutes, [INDIA])[0]
    assert f"{start:%a %d %H:%M:%S.%f}" == f"{first}.000000"


@pytest.mark.parametrize(
    "when",
    [
        When("today", part="morning"),  # it is evening already
        When("today", at=time(17)),
        When("tomorrow", at=time(23)),  # later than anyone is offered a call
        When(on=date(2026, 12, 24)),
        When("tomorrow", after=time(19), before=time(18)),
    ],
)
def test_nothing_is_offered_when_nothing_fits(when):
    assert offered(when) == []


def test_every_time_is_in_the_daytime_for_both_people():
    london = ZoneInfo("Europe/London")
    times = times_to_offer(windows_for(When(), 30, NOW), 30, [INDIA, london])
    assert len(times) == 3
    for start in times:
        assert all(8 <= start.astimezone(zone).hour < 22 for zone in (INDIA, london))


def test_a_long_call_only_goes_where_it_fits():
    start = NOW.replace(hour=19)
    window = Window(start, start + timedelta(minutes=45))
    assert times_to_offer([window], 60, [INDIA]) == []
    assert times_to_offer([window], 30, [INDIA]) == [start]


def test_the_times_on_offer_never_overlap():
    times = times_to_offer(windows_for(When("tomorrow"), 120, NOW), 120, [INDIA])
    gaps = [later - earlier for earlier, later in zip(times, times[1:], strict=False)]
    assert gaps and min(gaps) >= timedelta(minutes=150)


def test_taken_times_are_cut_out():
    def at(*hours) -> list[Window]:
        return [Window(NOW.replace(hour=a), NOW.replace(hour=b)) for a, b in hours]

    assert without(at((9, 12)), at((10, 11))) == at((9, 10), (11, 12))
    assert without(at((9, 12), (14, 16)), at((8, 10), (15, 20))) == at((10, 12), (14, 15))
    assert without(at((9, 12)), at((12, 13))) == at((9, 12))
    assert without(at((9, 12)), at((8, 13))) == []


SATURDAY_NOON = datetime(2026, 12, 26, 12, 0, tzinfo=INDIA)


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        (When(), None),
        (When("tomorrow"), "27 09:00"),
        (When("sunday", part="evening"), "27 18:00"),
        # It is past nine, so they mean the next one.
        (When("saturday"), "02 09:00"),
        (When("tomorrow", at=time(17)), "27 17:00"),
        (When(at=time(17)), "26 17:00"),
        (When(at=time(8)), "27 08:00"),
        (When("today", at=time(8)), "26 08:00"),
        (When("today"), "26 13:00"),
        (When("monday", before=time(11)), "28 10:00"),
        (When(on=date(2026, 12, 30), after=time(18)), "30 18:00"),
        (When("next_week"), "28 09:00"),
    ],
)
def test_when_to_remind(when, expected):
    at = time_to_remind(when, SATURDAY_NOON)
    assert (at and f"{at:%d %H:%M}") == expected


@pytest.mark.parametrize(
    ("when", "expected"),
    [
        (When(), "26 12:00 to 02 00:00"),
        (When("today"), "26 12:00 to 27 00:00"),
        (When("tomorrow"), "27 00:00 to 28 00:00"),
        (When("saturday"), "26 12:00 to 27 00:00"),
        (When("weekend"), "26 12:00 to 28 00:00"),
        (When("sunday", part="evening"), "27 17:00 to 27 21:00"),
        (When("monday", at=time(17)), "28 17:00 to 28 18:00"),
        (When(after=time(18)), "26 18:00 to 27 00:00"),
        (When("monday", before=time(11)), "28 00:00 to 28 11:00"),
        # It is over, and they still want to see it.
        (When("today", part="morning"), "26 08:00 to 26 12:00"),
        (When("monday", part="afternoon", after=time(18)), "28 00:00 to 29 00:00"),
    ],
)
def test_which_part_of_the_calendar(when, expected):
    span = span_of(when, SATURDAY_NOON)
    assert f"{span.start:%d %H:%M} to {span.end:%d %H:%M}" == expected
