from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

TZ = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def tz() -> ZoneInfo:
    return TZ


@pytest.fixture
def today_10am() -> datetime:
    """A deterministic reference moment for slot/rhythm tests."""
    return datetime(2026, 12, 25, 10, 0, tzinfo=TZ)
