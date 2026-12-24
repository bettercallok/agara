"""How an agent reaches the calendar tools: over MCP, on behalf of one user."""

import logging
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from agara.cal.server import AUDIENCE
from agara.config import get_settings
from agara.matching import Window
from agara.security import issue_jwt

log = logging.getLogger(__name__)

# Tests replace this to reach an in-process server.
http_client_factory: Callable[..., httpx2.AsyncClient] = httpx2.AsyncClient


async def _call(user_id: uuid.UUID, tool: str, arguments: dict[str, Any]) -> dict[str, Any] | None:
    """The tool's result, or None if the calendar cannot be reached. Call hours still work then."""
    token = issue_jwt("mcp", str(user_id), AUDIENCE)
    try:
        async with http_client_factory(headers={"Authorization": f"Bearer {token}"}, timeout=30) as http:
            transport = streamable_http_client(get_settings().calendar_mcp_url, http_client=http)
            async with Client(transport) as client:
                result = await client.call_tool(tool, arguments)
    except Exception as e:  # the transport raises exception groups of many kinds
        log.warning("calendar tool %s failed: %s", tool, type(e).__name__)
        return None
    if result.is_error or result.structured_content is None:
        log.warning("calendar tool %s returned an error", tool)
        return None
    return result.structured_content


async def busy_times(user_id: uuid.UUID, start: datetime, end: datetime) -> list[Window]:
    found = await _call(user_id, "get_busy_times", {"start": start.isoformat(), "end": end.isoformat()})
    return [Window.from_json(b) for b in found["busy"]] if found else []


async def create_event(
    user_id: uuid.UUID, title: str, start: datetime, minutes: int, meet: bool
) -> dict[str, Any]:
    arguments = {"title": title, "start": start.isoformat(), "minutes": minutes, "meet": meet}
    return await _call(user_id, "create_call_event", arguments) or {"event_id": None, "meet_url": None}


async def cancel_event(user_id: uuid.UUID, event_id: str) -> None:
    await _call(user_id, "cancel_call_event", {"event_id": event_id})
