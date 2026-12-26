"""Taking a booked call out of Google Calendar again. Google is a stand-in here."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import pytest

from app.calendar.calendars import GoogleCalendars
from app.features.moments.models import Moment

START = datetime(2026, 12, 27, 5, 30, tzinfo=UTC)
MEET = "https://meet.google.com/abc-defg-hij"


class Google:
    def __init__(self, *events):
        self.events = {event["id"]: event for event in events}
        self.calls = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[1]
        self.calls.append((request.method, dict(request.url.params)))
        if request.method == "POST":
            event = json.loads(request.content) | {"hangoutLink": MEET}
            self.events[event["id"]] = event
            return httpx.Response(200, json=event)
        if request.method == "DELETE":
            return httpx.Response(204 if self.events.pop(name, None) else 404)
        return httpx.Response(200, json={"items": list(self.events.values())})


@pytest.fixture
def google(monkeypatch):
    def start(*events):
        server, real = Google(*events), httpx.AsyncClient
        transport = httpx.MockTransport(server)
        monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(**kw, transport=transport))
        return server

    return start


async def token(_user_id):
    return "token"


def moment(**fields) -> Moment:
    usual = dict(minutes=20, way="meet", windows=[], options=[START], state="agreed")
    usual |= dict(chosen_start=START, join_url=MEET, expires_at=START + timedelta(days=1))
    return Moment(asker_id=UUID(int=1), person_id=UUID(int=2), **usual | fields)


def test_what_was_booked_is_removed_and_guests_are_told(google):
    server, call = google(), moment()
    asyncio.run(GoogleCalendars(token).book(call))
    assert len(server.events) == 1
    asyncio.run(GoogleCalendars(token).cancel(call))
    assert server.events == {} and server.calls[-1] == ("DELETE", {"sendUpdates": "all"})


def test_a_moved_call_gets_a_new_event(google):
    server, call = google(), moment()
    asyncio.run(GoogleCalendars(token).book(call))
    asyncio.run(GoogleCalendars(token).book(moment(id=call.id, round=2)))
    assert len(server.events) == 2


def test_an_older_booking_is_found_by_its_meet_link_and_nothing_else_goes(google):
    theirs = {"id": "dentist"}
    server = google({"id": "old", "hangoutLink": MEET}, theirs)
    asyncio.run(GoogleCalendars(token).cancel(moment()))
    assert list(server.events.values()) == [theirs]


def test_an_event_they_deleted_themselves_is_no_problem(google):
    server = google({"id": "dentist"})
    asyncio.run(GoogleCalendars(token).cancel(moment()))
    asyncio.run(GoogleCalendars(token).cancel(moment(join_url=None)))
    assert list(server.events) == ["dentist"]
