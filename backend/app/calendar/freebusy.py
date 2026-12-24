"""
Calendar client. Default is the mock; real Google Calendar hooks up behind
the same interface when Akshat lands OAuth + token storage.
"""
from __future__ import annotations

from datetime import datetime
from typing import Protocol
from zoneinfo import ZoneInfo

from app.calendar.mock_data import mock_freebusy
from app.calendar.slots import FreeBusy
from app.core.config import get_settings


class CalendarClient(Protocol):
    def get_free_slots(self, user_id: str, from_: datetime, to: datetime) -> FreeBusy: ...

    def create_event(self, user_id: str, start: datetime, minutes: int, title: str) -> str: ...


class MockCalendarClient:
    def get_free_slots(self, user_id: str, from_: datetime, to: datetime) -> FreeBusy:
        tz = from_.tzinfo
        assert isinstance(tz, ZoneInfo)
        return mock_freebusy(from_, to, tz)

    def create_event(self, user_id: str, start: datetime, minutes: int, title: str) -> str:
        # Returns a fake event id; real client calls Google Calendar API.
        return f"mock_evt_{user_id}_{int(start.timestamp())}"


class GoogleCalendarClient:
    """
    TODO(akshat / gauravi follow-up):
    - use google-auth-oauthlib to store per-user refresh token in Supabase
    - call Google Calendar v3 /freeBusy with calendarId=primary
    - translate busy windows into FreeBusy.slots (invert over [from, to])
    """

    def get_free_slots(self, user_id: str, from_: datetime, to: datetime) -> FreeBusy:
        raise NotImplementedError("GoogleCalendarClient not wired up yet; using mock.")

    def create_event(self, user_id: str, start: datetime, minutes: int, title: str) -> str:
        raise NotImplementedError


def get_calendar_client() -> CalendarClient:
    provider = get_settings().calendar_provider
    if provider == "google":
        return GoogleCalendarClient()
    return MockCalendarClient()
