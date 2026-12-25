from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo


def now(tz: ZoneInfo) -> datetime:
    return datetime.now(tz)


def is_quiet(moment: datetime, start_hour: int, end_hour: int) -> bool:
    """True when `moment` falls inside the quiet-hours window.

    start_hour / end_hour are local 24h ints; window may wrap midnight
    (e.g. 22 -> 8 means 10pm through 8am).
    """
    h = moment.hour + moment.minute / 60
    if start_hour <= end_hour:
        return start_hour <= h < end_hour
    # wrapped window
    return h >= start_hour or h < end_hour


def floor_to_quarter(moment: datetime) -> datetime:
    minute = (moment.minute // 15) * 15
    return moment.replace(minute=minute, second=0, microsecond=0)


def iso(moment: datetime) -> str:
    return moment.isoformat()


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s)


def day_bounds(moment: datetime) -> tuple[datetime, datetime]:
    start = datetime.combine(moment.date(), time.min, tzinfo=moment.tzinfo)
    end = start + timedelta(days=1)
    return start, end
