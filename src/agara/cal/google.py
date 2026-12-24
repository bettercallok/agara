"""The few Google Calendar calls we make.

The two scopes let us see *whether* someone is busy and manage a calendar we created ourselves. They do
not let us read the user's events, so hidden instructions in an event can never reach an agent.
"""

import asyncio
import uuid
from datetime import datetime, timedelta

import httpx

from agara.config import get_settings

SCOPES = (
    "https://www.googleapis.com/auth/calendar.freebusy",
    "https://www.googleapis.com/auth/calendar.app.created",
)
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/calendar/v3"


class NeedsReconnect(Exception):
    """The user removed access, or it ran out (after 7 days while Google has the app in testing)."""


class Google:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._http = httpx.AsyncClient(transport=transport, timeout=15)

    async def exchange_code(self, code: str, redirect_uri: str) -> dict:
        return await self._token(grant_type="authorization_code", code=code, redirect_uri=redirect_uri)

    async def access_token(self, refresh_token: str) -> str:
        return (await self._token(grant_type="refresh_token", refresh_token=refresh_token))["access_token"]

    async def _token(self, **data: str) -> dict:
        s = get_settings()
        secret = s.google_client_secret.get_secret_value() if s.google_client_secret else ""
        r = await self._http.post(
            TOKEN_URL, data={"client_id": s.google_client_id or "", "client_secret": secret, **data}
        )
        if r.status_code == 400 and r.json().get("error") == "invalid_grant":
            raise NeedsReconnect
        r.raise_for_status()
        return r.json()

    async def revoke(self, refresh_token: str) -> None:
        await self._http.post(REVOKE_URL, data={"token": refresh_token})

    async def busy(self, token: str, start: datetime, end: datetime) -> list[dict[str, str]]:
        body = {"timeMin": start.isoformat(), "timeMax": end.isoformat(), "items": [{"id": "primary"}]}
        data = await self._call("POST", "/freeBusy", token, json=body)
        primary = data["calendars"]["primary"]
        if primary.get("errors"):
            raise RuntimeError("Google could not read busy times")
        return [{"start": b["start"], "end": b["end"]} for b in primary.get("busy", [])]

    async def create_calendar(self, token: str) -> str:
        return (await self._call("POST", "/calendars", token, json={"summary": "Calls (AI Atlas)"}))["id"]

    async def create_event(
        self, token: str, calendar: str, title: str, start: datetime, minutes: int, meet: bool
    ) -> dict[str, str | None]:
        body: dict = {
            "summary": title,
            "start": {"dateTime": start.isoformat()},
            "end": {"dateTime": (start + timedelta(minutes=minutes)).isoformat()},
        }
        if meet:
            body["conferenceData"] = {
                "createRequest": {
                    "requestId": uuid.uuid4().hex,
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            }
        path = f"/calendars/{calendar}/events"
        event = await self._call("POST", path, token, params={"conferenceDataVersion": 1}, json=body)
        for _ in range(4):  # Google can take a moment to create the Meet link
            if not meet or event.get("hangoutLink"):
                break
            await asyncio.sleep(0.5)
            event = await self._call("GET", f"{path}/{event['id']}", token)
        return {"event_id": event["id"], "meet_url": event.get("hangoutLink")}

    async def delete_event(self, token: str, calendar: str, event_id: str) -> None:
        await self._call("DELETE", f"/calendars/{calendar}/events/{event_id}", token)

    async def _call(self, method: str, path: str, token: str, **kw) -> dict:
        r = await self._http.request(method, API + path, headers={"Authorization": f"Bearer {token}"}, **kw)
        r.raise_for_status()
        return r.json() if r.content else {}
