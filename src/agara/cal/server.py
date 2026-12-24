"""The calendar MCP server. Runs as its own process and is the only one that uses Google tokens.

The user comes from the signed token, never from a tool argument, so an agent cannot ask for someone
else's calendar.
"""

import uuid
from typing import Any
from urllib.parse import urlsplit

import uvicorn
from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import AwareDatetime, Field

from agara.cal.google import Google, NeedsReconnect
from agara.config import get_settings
from agara.db import sessionmaker
from agara.models import CalendarAccount
from agara.security import decrypt, read_jwt

AUDIENCE = "calendar-mcp"


class Verifier:
    async def verify_token(self, token: str) -> AccessToken | None:
        subject = read_jwt("mcp", token, AUDIENCE)
        if subject is None:
            return None
        return AccessToken(
            token=token,
            client_id="agara-agent",
            scopes=["calendar"],
            subject=subject,
            resource=get_settings().calendar_mcp_url,
        )


def build(google: Google) -> MCPServer:
    settings = get_settings()
    server = MCPServer(
        "agara-calendar",
        instructions="Busy times and call events for the signed-in person. Never event details.",
        token_verifier=Verifier(),
        auth=AuthSettings(
            issuer_url=settings.public_base_url,
            resource_server_url=settings.calendar_mcp_url,
            required_scopes=["calendar"],
            validate_token_resource=True,
        ),
    )

    async def account() -> tuple[CalendarAccount, str] | None:
        """The caller's calendar and a fresh Google token, or None if there is none to use."""
        access = get_access_token()
        if access is None or access.subject is None:
            raise PermissionError("no user")
        async with sessionmaker()() as db:
            row = await db.get(CalendarAccount, uuid.UUID(access.subject))
            if row is None or row.needs_reconnect:
                return None
            try:
                return row, await google.access_token(decrypt(row.refresh_token_enc))
            except NeedsReconnect:
                row.needs_reconnect = True
                await db.commit()
                return None

    @server.tool()
    async def get_busy_times(start: AwareDatetime, end: AwareDatetime) -> dict[str, Any]:
        """When the person is busy between start and end. Says only that they are busy, never why."""
        found = await account()
        if found is None:
            return {"connected": False, "busy": []}
        return {"connected": True, "busy": await google.busy(found[1], start, end)}

    @server.tool()
    async def create_call_event(
        title: str, start: AwareDatetime, minutes: int = Field(ge=5, le=120), meet: bool = False
    ) -> dict[str, Any]:
        """Add a call to the person's separate calls calendar, with a Google Meet link if asked."""
        found = await account()
        if found is None:
            return {"connected": False, "event_id": None, "meet_url": None}
        row, token = found
        calendar = row.calendar_id or await _make_calendar(google, row.user_id, token)
        return {"connected": True, **await google.create_event(token, calendar, title, start, minutes, meet)}

    @server.tool()
    async def cancel_call_event(event_id: str) -> dict[str, Any]:
        """Remove a call that this server added."""
        found = await account()
        if found is None or not found[0].calendar_id or not event_id.isalnum():
            return {"removed": False}
        await google.delete_event(found[1], found[0].calendar_id, event_id)
        return {"removed": True}

    return server


async def _make_calendar(google: Google, user_id: uuid.UUID, token: str) -> str:
    async with sessionmaker()() as db:
        row = await db.get(CalendarAccount, user_id, with_for_update=True)
        if row is None:
            raise RuntimeError("calendar was disconnected")
        if row.calendar_id is None:
            row.calendar_id = await google.create_calendar(token)
            await db.commit()
        return row.calendar_id


def app(google: Google | None = None):
    host = urlsplit(get_settings().calendar_mcp_url).netloc
    return build(google or Google()).streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(allowed_hosts=[host]),
    )


if __name__ == "__main__":
    uvicorn.run(app(), host="0.0.0.0", port=8100)
