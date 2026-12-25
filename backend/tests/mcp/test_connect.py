"""Calls the server the way an agent does: over HTTP, with a token."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from uuid import uuid4

import httpx2
import pytest
from fastapi import FastAPI
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app.mcp.approvals import MemoryApprovals
from app.mcp.connect import build_connect_server, connect_app, send_thought_details
from app.mcp.tokens import ToolTokens

from ..conftest import DADI, OM, RIYA, send

URL = "https://atlas.test/mcp/connect/"
KEY = b"k" * 32
BOTH = ["list_circle", "send_thought"]


@pytest.fixture
def approvals():
    return MemoryApprovals()


@pytest.fixture
def connected(context, approvals):
    """An HTTP client for the server, mounted as docs/voice-guest.md shows."""

    @asynccontextmanager
    async def connect(token):
        server = build_connect_server(context, approvals, ToolTokens(KEY))

        @asynccontextmanager
        async def lifespan(_):
            async with server.session_manager.run():
                yield

        app = FastAPI(lifespan=lifespan)
        app.mount("/mcp/connect", connect_app(server, context.settings.public_url))
        async with (
            app.router.lifespan_context(app),
            httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app), headers={"Authorization": f"Bearer {token}"}
            ) as http,
        ):
            yield http

    return connect


@pytest.fixture
def call(connected):
    """Calls one tool as a user."""

    def run(tool, arguments=None, user=OM, tools=BOTH):
        async def go():
            async with (
                connected(ToolTokens(KEY).issue(user, tools)) as http,
                Client(streamable_http_client(URL, http_client=http)) as client,
            ):
                return await client.call_tool(tool, arguments or {})

        return asyncio.run(go())

    return run


@pytest.fixture
def note(om):
    """A line Om has written to Dadi but not sent, and the details on its confirm card."""
    thought_id = send(om, "text", None, words="hello").json()["id"]
    return send_thought_details(DADI.id, "text", thought_id)


def test_list_circle_shows_only_this_persons_circle(call):
    def nicknames(user):
        return [p["nickname"] for p in call("list_circle", user=user).structured_content["result"]]

    assert nicknames(OM) == ["Dadi"] and nicknames(RIYA) == ["Nani"]


def test_a_yes_sends_once(call, approvals, om, note, context):
    context.directory.circles = {OM: [replace(DADI, whatsapp_phone="+919876543210")]}
    arguments = note | {"approval_id": str(approvals.approve(OM, "send_thought", note))}
    first = call("send_thought", arguments)
    assert not first.is_error
    # The agent gets a link that works, but not Dadi's number.
    assert first.structured_content["whatsapp_url"].startswith("https://wa.me/?text=")
    assert "98765" not in str(first)
    assert om.get(f"/v1/thoughts/{note['content_id']}").json()["sent_at"]
    assert call("send_thought", arguments).is_error


@pytest.mark.parametrize("approve_as", ["nobody", "someone else", "another thought"])
def test_nothing_is_sent_without_the_right_yes(call, approvals, om, note, approve_as):
    approval_id = {
        "nobody": uuid4(),
        "someone else": approvals.approve(RIYA, "send_thought", note),
        "another thought": approvals.approve(
            OM, "send_thought", note | {"content_id": str(uuid4())}
        ),
    }[approve_as]
    assert call("send_thought", note | {"approval_id": str(approval_id)}).is_error
    assert om.get(f"/v1/thoughts/{note['content_id']}").json()["sent_at"] is None


def test_another_user_cannot_send_it_even_with_a_yes(call, approvals, note):
    arguments = note | {"approval_id": str(approvals.approve(RIYA, "send_thought", note))}
    assert call("send_thought", arguments, user=RIYA).is_error


def test_a_token_only_allows_the_tools_it_names(call, approvals, note):
    arguments = note | {"approval_id": str(approvals.approve(OM, "send_thought", note))}
    assert call("send_thought", arguments, tools=["list_circle"]).is_error


@pytest.mark.parametrize(
    "token",
    [
        ToolTokens(b"x" * 32).issue(OM, BOTH),
        ToolTokens(KEY, clock=lambda: 0).issue(OM, BOTH),
        "nonsense",
    ],
    ids=["another key", "expired", "nonsense"],
)
def test_a_bad_token_is_refused_before_any_tool_runs(connected, token):
    async def status():
        async with connected(token) as http:
            request = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
            return (await http.post(URL, json=request)).status_code

    assert asyncio.run(status()) == 401
