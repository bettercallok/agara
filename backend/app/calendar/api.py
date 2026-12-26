"""Connecting your Google Calendar, and taking it away again."""

import logging
from datetime import timedelta
from typing import Annotated
from uuid import UUID, uuid4

import httpx
import jwt
from fastapi import APIRouter, Cookie, Depends, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from app.features.moments.models import now
from app.voice.context import Owner
from app.voice.errors import Refused

from . import google_oauth
from .tokens import GoogleTokens

log = logging.getLogger("agara.calendar")
router = APIRouter(prefix="/v1/calendar", tags=["calendar"])

COOKIE = "agara_calendar"
LASTS = timedelta(minutes=10)


class CalendarOut(BaseModel):
    # False when this server has no Google client, and nobody can connect.
    is_available: bool
    is_connected: bool
    email: str | None = None


class GoToOut(BaseModel):
    url: str


def get_tokens(request: Request) -> GoogleTokens | None:
    return request.app.state.google


Tokens = Annotated[GoogleTokens | None, Depends(get_tokens)]


@router.get("")
async def show(owner: Owner, tokens: Tokens) -> CalendarOut:
    account = await tokens.account(owner) if tokens else None
    return CalendarOut(
        is_available=tokens is not None,
        is_connected=account is not None,
        email=account.email if account else None,
    )


@router.post("/connect")
async def connect(owner: Owner, tokens: Tokens, request: Request, response: Response) -> GoToOut:
    """Where to send the browser. Google then sends it back to `callback`."""
    if tokens is None:
        raise Refused("Google Calendar isn't set up on this server yet.")
    # Google's answer carries no login. The signed state says whose it is, and the cookie that it
    # came back to the same browser, so nobody can be tricked into connecting a stranger's account.
    browser = uuid4().hex
    state = jwt.encode(
        {"sub": str(owner), "browser": browser, "exp": now() + LASTS},
        tokens.client_secret,
        "HS256",
    )
    response.set_cookie(
        COOKIE,
        browser,
        max_age=int(LASTS.total_seconds()),
        path=router.prefix,
        httponly=True,
        samesite="lax",
        secure=_home(request).startswith("https://"),
    )
    return GoToOut(
        url=google_oauth.build_authorize_url(tokens.client_id, _return_to(request), state)
    )


@router.get("/callback", include_in_schema=False)
async def callback(
    request: Request,
    tokens: Tokens,
    state: str = "",
    code: str = "",
    browser: Annotated[str, Cookie(alias=COOKIE)] = "",
) -> RedirectResponse:
    result = await _finish(request, tokens, state, code, browser)
    answer = RedirectResponse(f"{_home(request)}/settings?calendar={result}", 303)
    answer.delete_cookie(COOKIE, path=router.prefix)
    return answer


@router.delete("", status_code=204)
async def disconnect(owner: Owner, tokens: Tokens) -> None:
    if tokens:
        await tokens.disconnect(owner)


async def _finish(
    request: Request, tokens: GoogleTokens | None, state: str, code: str, browser: str
) -> str:
    if tokens is None:
        return "failed"
    try:
        kept = jwt.decode(
            state, tokens.client_secret, ["HS256"], options={"require": ["exp", "sub", "browser"]}
        )
    except jwt.InvalidTokenError:
        return "failed"
    if not code or not browser or kept["browser"] != browser:
        return "failed"
    try:
        found = await google_oauth.exchange_code(
            tokens.client_id, tokens.client_secret, _return_to(request), code
        )
    except httpx.HTTPError as error:
        log.error("calendar connect failed: %s", type(error).__name__)
        return "failed"
    # Google lets people untick each permission, and the calendar needs both.
    if not found.refresh_token or not google_oauth.CALENDAR_SCOPES <= found.scopes:
        return "incomplete"
    await tokens.connect(UUID(kept["sub"]), found)
    return "connected"


def _home(request: Request) -> str:
    return request.app.state.settings.public_url.rstrip("/")


def _return_to(request: Request) -> str:
    """Must be listed, letter for letter, in the Google client's redirect addresses."""
    return f"{_home(request)}{router.prefix}/callback"
