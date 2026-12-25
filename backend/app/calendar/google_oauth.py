"""
Google OAuth 2.0 helpers for Calendar access.

Scopes:
- https://www.googleapis.com/auth/calendar.events  (create events, Meet links)
- https://www.googleapis.com/auth/calendar.readonly (freeBusy)
- openid email profile  (only for the account's email, to invite the other)

Configure in .env:
  GOOGLE_CLIENT_ID=...
  GOOGLE_CLIENT_SECRET=...

The redirect address is PUBLIC_URL followed by /v1/calendar/callback.

Testing-mode OAuth: add every teammate's Gmail as a test user in the Google
Cloud console or the callback will reject them. The plan allows up to 100 test
users for 7 days (26 Dec deadline).
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlencode

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
CALENDAR_SCOPES = {
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.readonly",
}
SCOPES = [
    *sorted(CALENDAR_SCOPES),
    "openid",
    "email",
    "profile",
]


@dataclass(frozen=True)
class OAuthTokens:
    access_token: str
    refresh_token: str | None
    expires_in: int  # seconds
    email: str | None
    # What the person really allowed. Google shows a tick box for each.
    scopes: frozenset[str] = frozenset()


def build_authorize_url(
    client_id: str, redirect_uri: str, state: str,
) -> str:
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",     # so we get a refresh_token
        "prompt": "consent",          # force refresh_token on re-connect
        "include_granted_scopes": "true",
        "state": state,
    }
    return f"{AUTH_URL}?{urlencode(params)}"


async def exchange_code(
    client_id: str, client_secret: str, redirect_uri: str, code: str,
) -> OAuthTokens:
    import httpx

    data = {
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "code": code,
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(TOKEN_URL, data=data)
        r.raise_for_status()
        body = r.json()

    # The id_token carries the email in its payload (base64 JWT body).
    email: str | None = None
    id_token = body.get("id_token")
    if id_token:
        email = _email_from_id_token(id_token)

    return OAuthTokens(
        access_token=body["access_token"],
        refresh_token=body.get("refresh_token"),
        expires_in=int(body.get("expires_in", 3600)),
        email=email,
        scopes=frozenset(body.get("scope", "").split()),
    )


async def refresh_access_token(
    client_id: str, client_secret: str, refresh_token: str,
) -> OAuthTokens:
    import httpx

    data = {
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(TOKEN_URL, data=data)
        r.raise_for_status()
        body = r.json()
    return OAuthTokens(
        access_token=body["access_token"],
        refresh_token=body.get("refresh_token", refresh_token),
        expires_in=int(body.get("expires_in", 3600)),
        email=None,
    )


async def revoke(token: str) -> None:
    """Tell Google we are done. If it can't be reached, the token is already forgotten here."""
    import httpx

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(REVOKE_URL, data={"token": token})
    except httpx.HTTPError:
        pass


def _email_from_id_token(id_token: str) -> str | None:
    import base64
    import json

    try:
        _header, payload, _sig = id_token.split(".")
        padded = payload + "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded))
        return data.get("email")
    except Exception:
        return None
