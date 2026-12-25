"""Short-lived tokens that say who the agent works for and which tools it may use."""

import base64
import hashlib
import hmac
import json
import time
from collections.abc import Callable, Iterable
from uuid import UUID

from mcp.server.auth.provider import AccessToken

LASTS_SECONDS = 300


class ToolTokens:
    """Issues and checks tokens. Pass it to an MCP server as its `token_verifier`."""

    def __init__(self, key: bytes, clock: Callable[[], float] = time.time):
        if len(key) < 32:
            raise ValueError("AGENT_SIGNING_KEY must be at least 32 bytes.")
        self._key, self._clock = key, clock

    def issue(self, user_id: UUID, tools: Iterable[str]) -> str:
        claims = {
            "sub": str(user_id),
            "tools": sorted(tools),
            "exp": int(self._clock()) + LASTS_SECONDS,
        }
        body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode()
        return f"{body}.{self._sign(body)}"

    async def verify_token(self, token: str) -> AccessToken | None:
        body, _, signature = token.partition(".")
        if not hmac.compare_digest(signature.encode(), self._sign(body).encode()):
            return None
        # Only our own code can have written what is inside, so it needs no more checks.
        claims = json.loads(base64.urlsafe_b64decode(body))
        if claims["exp"] <= self._clock():
            return None
        return AccessToken(
            token=token,
            client_id="ai-atlas-agent",
            subject=claims["sub"],
            scopes=claims["tools"],
            expires_at=claims["exp"],
        )

    def _sign(self, body: str) -> str:
        return hmac.new(self._key, body.encode(), hashlib.sha256).hexdigest()
