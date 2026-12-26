"""
`Calendars` for Om's VoiceContext (features/moments/service.py).

Three concrete implementations:
- NoCalendars: returns windows unchanged, book returns None (SRS default)
- MockCalendars: reuses the existing mock_freebusy pattern for dev + tests
- GoogleCalendars: calls Google Calendar v3 (freeBusy + events.insert with
  conferenceData.createRequest for a Meet link). Takes a token_provider
  callback that returns an access token for a given user_id (refresh
  happens inside the token store).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, tzinfo
from typing import Awaitable, Callable, Protocol
from uuid import UUID

from app.calendar.events import CalendarEvent
from app.calendar.freebusy import get_calendar_client
from app.features.moments.models import Moment, Window

# `chosen_start` is None until a time is agreed; GoogleCalendars.book assumes
# the caller is Om's moments.service._book, which only invokes it after
# moment.state == "agreed" (so `chosen_start` is always set there).


# --- Protocol ---------------------------------------------------------------
class Calendars(Protocol):
    async def free(self, user_id: UUID, windows: list[Window]) -> list[Window]: ...
    async def book(self, moment: Moment) -> str | None: ...
    async def cancel(self, moment: Moment) -> None: ...
    async def events(self, user_id: UUID, span: Window) -> list[CalendarEvent] | None: ...


# --- No calendar: everyone is free, no Meet link ----------------------------
class NoCalendars:
    """Default when no calendar is connected (SRS update: "return unchanged")."""

    async def free(self, user_id: UUID, windows: list[Window]) -> list[Window]:
        return windows

    async def book(self, moment: Moment) -> str | None:
        return None

    async def cancel(self, moment: Moment) -> None:
        return None

    async def events(self, user_id: UUID, span: Window) -> list[CalendarEvent] | None:
        return None


# --- Mock: deterministic pattern for dev ------------------------------------
class MockCalendars:
    """Uses the existing mock_freebusy pattern."""

    def __init__(self):
        self._client = get_calendar_client()

    async def free(self, user_id: UUID, windows: list[Window]) -> list[Window]:
        if not windows:
            return []
        lo = min(w.start for w in windows)
        hi = max(w.end for w in windows)
        fb = self._client.get_free_slots(user_id, lo, hi)
        result: list[Window] = []
        for w in windows:
            for s in fb.slots:
                start = max(w.start, s.start)
                end = min(w.end, s.end)
                if start < end:
                    result.append(Window(start=start, end=end))
        return result

    async def book(self, moment: Moment) -> str | None:
        # The mock does not generate a Meet link; the asker pastes one (SRS).
        return None

    async def cancel(self, moment: Moment) -> None:
        return None

    async def events(self, user_id: UUID, span: Window) -> list[CalendarEvent] | None:
        return None


# --- Google: real API calls -------------------------------------------------
TokenProvider = Callable[[UUID], Awaitable[str | None]]

GOOGLE_API = "https://www.googleapis.com"
MOST_EVENTS = 20


@dataclass
class GoogleCalendars:
    """
    Google Calendar v3 for `free` (freeBusy) and `book` (events.insert with
    conferenceData). `token_provider(user_id)` returns a fresh access token or
    None if that user hasn't connected their calendar yet (then `free` returns
    the windows unchanged and `book` returns None).

    Needs httpx (already in pyproject.toml). The real token refresh and storage
    live in `app.calendar.tokens` (see also migration 0020_calendar_accounts.sql).
    """

    token_provider: TokenProvider
    # The signed-in Google account email for the "other" user, when known.
    # Passed as an attendee so a booked event shows on both calendars when the
    # other person has also connected Google. Keyed by app user_id.
    email_lookup: Callable[[UUID], Awaitable[str | None]] = field(
        default_factory=lambda: _no_email
    )

    async def free(self, user_id: UUID, windows: list[Window]) -> list[Window]:
        if not windows:
            return []
        token = await self.token_provider(user_id)
        if token is None:
            # Not connected — the plan says "return unchanged".
            return windows

        lo = min(w.start for w in windows)
        hi = max(w.end for w in windows)
        busy = await _freebusy(token, lo, hi)
        return _subtract_busy(windows, busy)

    async def book(self, moment: Moment) -> str | None:
        if moment.chosen_start is None:
            return None  # Om's _book only calls us for agreed moments
        token = await self.token_provider(moment.asker_id)
        if token is None:
            return None
        attendees: list[dict[str, str]] = []
        if moment.other_id is not None:
            email = await self.email_lookup(moment.other_id)
            if email:
                attendees.append({"email": email})
        return await _insert_event(
            token=token,
            start=moment.chosen_start,
            end=moment.chosen_start + timedelta(minutes=moment.minutes),
            summary="Agara call",
            attendees=attendees,
            conference_request_id=str(moment.id),
            event_id=_event_id(moment),
        )

    async def cancel(self, moment: Moment) -> None:
        """Remove the event that `book` made. Google tells everyone who was invited."""
        token = await self.token_provider(moment.asker_id)
        if token is None or moment.chosen_start is None:
            return
        end = moment.chosen_start + timedelta(minutes=moment.minutes)
        await _delete_event(token, _event_id(moment), moment.join_url, moment.chosen_start, end)

    async def events(self, user_id: UUID, span: Window) -> list[CalendarEvent] | None:
        """What is in their own calendar, soonest first. None if none is connected."""
        token = await self.token_provider(user_id)
        return None if token is None else await _list_events(token, span)


async def _no_email(_user_id: UUID) -> str | None:
    return None


# --- HTTP helpers (import httpx lazily so tests don't need network) ---------
async def _freebusy(token: str, lo: datetime, hi: datetime) -> list[Window]:
    """Returns the busy windows for the signed-in user, in UTC."""
    import httpx

    payload = {
        "timeMin": lo.isoformat(),
        "timeMax": hi.isoformat(),
        "items": [{"id": "primary"}],
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(
            f"{GOOGLE_API}/calendar/v3/freeBusy",
            headers={"Authorization": f"Bearer {token}"},
            json=payload,
        )
        r.raise_for_status()
        data = r.json()
    busy = data.get("calendars", {}).get("primary", {}).get("busy", [])
    return [
        Window(
            start=datetime.fromisoformat(b["start"].replace("Z", "+00:00")),
            end=datetime.fromisoformat(b["end"].replace("Z", "+00:00")),
        )
        for b in busy
    ]


async def _list_events(token: str, span: Window) -> list[CalendarEvent]:
    import httpx

    params = {
        "timeMin": span.start.isoformat(),
        "timeMax": span.end.isoformat(),
        "singleEvents": "true",  # each day of a weekly event on its own
        "orderBy": "startTime",
        "maxResults": str(MOST_EVENTS),
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.get(
            f"{GOOGLE_API}/calendar/v3/calendars/primary/events",
            headers={"Authorization": f"Bearer {token}"},
            params=params,
        )
        r.raise_for_status()
        items = r.json().get("items", [])
    return [_event(item, span.start.tzinfo) for item in items if not _was_declined(item)]


def _was_declined(item: dict) -> bool:
    return any(
        guest.get("self") and guest.get("responseStatus") == "declined"
        for guest in item.get("attendees", [])
    )


def _event(item: dict, zone: tzinfo | None) -> CalendarEvent:
    def read(edge: dict) -> datetime:
        if "dateTime" in edge:
            return datetime.fromisoformat(edge["dateTime"])
        # A whole day has a date and no time zone, so it is that day where the person is.
        return datetime.fromisoformat(edge["date"]).replace(tzinfo=zone)

    return CalendarEvent(
        title=item.get("summary", ""),
        start=read(item["start"]),
        end=read(item["end"]),
        all_day="date" in item["start"],
    )


async def _insert_event(
    token: str,
    start: datetime,
    end: datetime,
    summary: str,
    attendees: list[dict[str, str]],
    conference_request_id: str,
    event_id: str,
) -> str | None:
    """Creates a Google Calendar event with a Meet link. Returns the hangoutLink."""
    import httpx

    event = {
        "id": event_id,
        "summary": summary,
        "start": {"dateTime": start.isoformat()},
        "end": {"dateTime": end.isoformat()},
        "attendees": attendees,
        "conferenceData": {
            "createRequest": {
                "requestId": conference_request_id,
                "conferenceSolutionKey": {"type": "hangoutsMeet"},
            },
        },
    }
    params = {"conferenceDataVersion": "1", "sendUpdates": "all"}
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(
            f"{GOOGLE_API}/calendar/v3/calendars/primary/events",
            headers={"Authorization": f"Bearer {token}"},
            params=params,
            json=event,
        )
        r.raise_for_status()
        data = r.json()
    return data.get("hangoutLink")


def _event_id(moment: Moment) -> str:
    """Ours, so the event can be found again. A new one each round, as Google never reuses one."""
    return f"{moment.id.hex}{moment.round:03d}"


async def _delete_event(
    token: str, event_id: str, meet_link: str | None, start: datetime, end: datetime
) -> None:
    import httpx

    events = f"{GOOGLE_API}/calendar/v3/calendars/primary/events"
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(timeout=10.0, headers=headers) as client:

        async def delete(which: str) -> bool:
            r = await client.delete(f"{events}/{which}", params={"sendUpdates": "all"})
            if r.status_code in (404, 410):
                return False
            r.raise_for_status()
            return True

        if await delete(event_id) or meet_link is None:
            return
        # Booked before events had our own ID. Its Meet link says which one it is.
        span = {"timeMin": start.isoformat(), "timeMax": end.isoformat(), "singleEvents": "true"}
        r = await client.get(events, params=span)
        r.raise_for_status()
        for item in r.json().get("items", []):
            if item.get("hangoutLink") == meet_link:
                await delete(item["id"])


# --- Pure helpers for mock + test -------------------------------------------
def _subtract_busy(windows: list[Window], busy: list[Window]) -> list[Window]:
    """What is left of `windows` once `busy` is cut out. Same semantics as
    Om's `features/moments/models.without()`."""
    for b in busy:
        pieces: list[Window] = []
        for w in windows:
            if b.end <= w.start or b.start >= w.end:
                pieces.append(w)
                continue
            if b.start > w.start:
                pieces.append(Window(start=w.start, end=b.start))
            if b.end < w.end:
                pieces.append(Window(start=b.end, end=w.end))
        windows = [p for p in pieces if p.start < p.end]
    return windows
