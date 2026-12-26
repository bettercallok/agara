"""Connecting a Google Calendar. Google itself is replaced by a stand-in."""

import base64
import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient

from app.calendar.calendars import GoogleCalendars
from app.calendar.google_oauth import CALENDAR_SCOPES
from app.calendar.tokens import CalendarAccount, GoogleTokens, MemoryCalendarAccounts
from app.core.config import Settings
from app.features.moments.models import Window
from app.main import create_app
from app.voice.settings import VoiceSettings

from .conftest import OM, TZ

HEADERS = {"X-Demo-User": "00000000-0000-4000-8000-000000000001"}
OTHER = {"X-Demo-User": "00000000-0000-4000-8000-000000000002"}
SECRET = "a client secret that is long enough for signing"


class Google:
    """Answers every call the app makes to Google, and remembers them."""

    def __init__(self):
        self.asked: list[httpx.Request] = []
        self.scope = " ".join(CALENDAR_SCOPES)
        self.status, self.problem = 200, None
        self.items: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(request)
        if self.problem:
            return httpx.Response(self.status, json={"error": self.problem})
        if request.url.path == "/token":
            claims = base64.urlsafe_b64encode(json.dumps({"email": "om@example.com"}).encode())
            return httpx.Response(
                200,
                json={
                    "access_token": f"access-{len(self.asked)}",
                    "refresh_token": "refresh",
                    "expires_in": 3600,
                    "scope": self.scope,
                    "id_token": f"h.{claims.decode()}.s",
                },
            )
        return httpx.Response(200, json={"items": self.items})

    def paths(self):
        return [request.url.path for request in self.asked]


@pytest.fixture
def google(monkeypatch):
    stand_in, real = Google(), httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: real(**kwargs | {"transport": httpx.MockTransport(stand_in)}),
    )
    return stand_in


@pytest.fixture
def client(tmp_path, google):
    settings = Settings(app_env="development", google_client_id="id", google_client_secret=SECRET)
    voice = VoiceSettings(
        app_env="development", local_files_dir=tmp_path, guest_page=tmp_path / "guest.html"
    )
    client = TestClient(
        create_app(settings, voice), base_url="http://localhost:8000", follow_redirects=False
    )
    setup = {
        "name": "Om",
        "agent_name": "Mitra",
        "language": "en-IN",
        "time_zone": "Asia/Kolkata",
        "quiet_from": "22:00",
        "quiet_until": "08:00",
        "agrees_to_sarvam": True,
    }
    for who in (HEADERS, OTHER):
        assert client.put("/v1/me", json=setup, headers=who).status_code == 200
    return client


def start(client, who=HEADERS) -> str:
    url = client.post("/v1/calendar/connect", headers=who).json()["url"]
    asked = parse_qs(urlparse(url).query)
    assert asked["redirect_uri"] == ["http://localhost:8000/v1/calendar/callback"]
    return asked["state"][0]


def finish(client, state, code="code") -> str:
    answer = client.get("/v1/calendar/callback", params={"state": state, "code": code})
    assert answer.status_code == 303
    return answer.headers["location"]


def test_connect_and_disconnect(client, google):
    nothing = {"is_available": True, "is_connected": False, "email": None}
    assert client.get("/v1/calendar", headers=HEADERS).json() == nothing

    where = finish(client, start(client))
    assert where == "http://localhost:8000/settings?calendar=connected"
    mine = client.get("/v1/calendar", headers=HEADERS).json()
    assert mine == {"is_available": True, "is_connected": True, "email": "om@example.com"}
    assert client.get("/v1/calendar", headers=OTHER).json() == nothing

    assert client.delete("/v1/calendar", headers=HEADERS).status_code == 204
    assert client.get("/v1/calendar", headers=HEADERS).json() == nothing
    assert google.paths()[-1] == "/revoke"


def test_only_the_browser_that_started_can_finish(client, google):
    state = start(client)
    client.cookies.clear()
    assert finish(client, state).endswith("calendar=failed")
    # A second browser, with its own request open, can't use the first one's.
    start(client, OTHER)
    assert finish(client, state).endswith("calendar=failed")
    assert finish(client, "forged").endswith("calendar=failed")
    assert google.asked == []


def test_saying_no_at_google_connects_nothing(client):
    assert finish(client, start(client), code="").endswith("calendar=failed")


def test_an_unticked_permission_is_noticed(client, google):
    google.scope = "https://www.googleapis.com/auth/calendar.events openid"
    assert finish(client, start(client)).endswith("calendar=incomplete")
    assert not client.get("/v1/calendar", headers=HEADERS).json()["is_connected"]


def test_without_a_google_client_nobody_is_offered_it(tmp_path):
    voice = VoiceSettings(app_env="development", local_files_dir=tmp_path)
    app = create_app(Settings(app_env="development"), voice)
    assert app.state.google is None


@pytest.fixture
def tokens():
    accounts = MemoryCalendarAccounts()
    accounts.rows[OM] = CalendarAccount(OM, "om@example.com", "refresh")
    return GoogleTokens("id", SECRET, accounts)


async def test_an_access_token_is_used_until_it_runs_out(google, tokens, monkeypatch):
    assert await tokens.access_token(OM) == await tokens.access_token(OM)
    assert len(google.asked) == 1
    later = datetime.now(UTC) + timedelta(hours=1)
    monkeypatch.setattr("app.calendar.tokens.now", lambda: later)
    await tokens.access_token(OM)
    assert len(google.asked) == 2
    assert await tokens.access_token(UUID(int=99)) is None


async def test_access_taken_back_at_google_counts_as_not_connected(google, tokens):
    google.status, google.problem = 400, "invalid_grant"
    assert await tokens.access_token(OM) is None
    assert await tokens.account(OM) is None


async def test_google_being_down_keeps_the_connection(google, tokens):
    google.status, google.problem = 503, "backend_error"
    with pytest.raises(httpx.HTTPStatusError):
        await tokens.access_token(OM)
    assert await tokens.account(OM)


async def test_events_are_read_and_declined_ones_left_out(google, tokens):
    google.items = [
        {"start": {"date": "2026-12-27"}, "end": {"date": "2026-12-28"}, "summary": "Holiday"},
        {
            "start": {"dateTime": "2026-12-27T19:00:00+05:30"},
            "end": {"dateTime": "2026-12-27T19:20:00+05:30"},
        },
        {
            "start": {"dateTime": "2026-12-27T20:00:00+05:30"},
            "end": {"dateTime": "2026-12-27T21:00:00+05:30"},
            "summary": "No thanks",
            "attendees": [{"self": True, "responseStatus": "declined"}],
        },
    ]
    day = datetime(2026, 12, 27, tzinfo=TZ)
    calendars = GoogleCalendars(tokens.access_token)
    holiday, unnamed = await calendars.events(OM, Window(day, day + timedelta(days=1)))
    assert (holiday.title, holiday.all_day, holiday.start) == ("Holiday", True, day)
    assert (unnamed.title, unnamed.all_day) == ("", False)
    assert await calendars.events(UUID(int=99), Window(day, day)) is None
