"""The `connect` server: who is in the circle, and sending a thought to one of them.

Find and ask for a moment belong here too, and can be added the same way.
"""

from typing import TypedDict
from urllib.parse import urlsplit
from uuid import UUID

from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.applications import Starlette

from app.features.guest import service as guest
from app.features.thoughts import service as thoughts
from app.features.thoughts.models import Kind
from app.voice.context import VoiceContext
from app.voice.errors import KindError

from .approvals import Approvals
from .tokens import ToolTokens


class CirclePerson(TypedDict):
    person_id: str
    nickname: str


class SentThought(TypedDict):
    thought_id: str
    whatsapp_url: str


def build_connect_server(ctx: VoiceContext, approvals: Approvals, tokens: ToolTokens) -> MCPServer:
    server = MCPServer(
        "connect",
        instructions="Reach the people in this person's circle.",
        token_verifier=tokens,
        auth=AuthSettings(issuer_url=ctx.settings.public_url, resource_server_url=None),
    )

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    async def list_circle() -> list[CirclePerson]:
        """The nicknames and IDs of the people in this circle."""
        people = await ctx.directory.people(_owner_allowed("list_circle"))
        return [{"person_id": str(p.id), "nickname": p.nickname} for p in people]

    @server.tool(annotations=ToolAnnotations(readOnlyHint=False, idempotentHint=False))
    async def send_thought(
        person_id: UUID, kind: Kind, content_id: UUID, approval_id: UUID
    ) -> SentThought:
        """Make the link for a thought the person has already recorded or written.

        content_id is that thought's ID, so no words can be added here. approval_id comes from
        the person tapping confirm, and works once.
        """
        owner_id = _owner_allowed("send_thought")
        details = send_thought_details(person_id, kind, content_id)
        try:
            thought = await thoughts.get(ctx, owner_id, content_id)
            if (thought.person_id, thought.kind) != (person_id, kind):
                raise ToolError("That thought is for someone else. Show a new confirm card.")
            if not await approvals.use(owner_id, approval_id, "send_thought", details):
                raise ToolError("This needs a new yes from the person. Show a confirm card.")
            share = await guest.share(ctx, owner_id, content_id)
        except KindError as error:
            raise ToolError(str(error)) from None
        # The agent reads this, so it gets the link that does not hold the person's number.
        return {
            "thought_id": str(content_id),
            "whatsapp_url": guest.whatsapp_link(share.message),
        }

    return server


def send_thought_details(person_id: UUID, kind: Kind, content_id: UUID) -> dict[str, str]:
    """What a confirm card for send_thought must be approved with."""
    return {"person_id": str(person_id), "kind": kind, "content_id": str(content_id)}


def connect_app(server: MCPServer, public_url: str) -> Starlette:
    """The web app to mount. Each request stands alone, so any copy of it can answer."""
    host = urlsplit(public_url).netloc
    return server.streamable_http_app(
        streamable_http_path="/",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            allowed_hosts=[host], allowed_origins=[public_url.rstrip("/")]
        ),
    )


def _owner_allowed(tool: str) -> UUID:
    """The signed-in person, from the token alone. No tool takes a user ID."""
    token = get_access_token()
    if token is None or token.subject is None or tool not in token.scopes:
        raise ToolError(f"This token does not allow {tool}.")
    return UUID(token.subject)
