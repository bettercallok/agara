"""Who is asking. The browser signs in with Supabase, and sends its token with every request.

Without Supabase, development has a demo login: the browser says who it is in `X-Demo-User`.
That is refused anywhere else.
"""

import logging
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Header, HTTPException, status

from app.core.config import Settings, get_settings

log = logging.getLogger("agara.auth")

# A deterministic UUID for the dev demo user; never issued to a real account.
DEMO_USER_ID: UUID = UUID("00000000-0000-0000-0000-00000000de40")

# Only signatures made with a private key. A shared secret would have to be on our server too.
ALGORITHMS = ["ES256", "RS256"]


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    # From their Google account, to fill in the setup form. They can change it there.
    name: str = ""


DEMO_USER = CurrentUser(id=DEMO_USER_ID)


def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
    x_demo_user: Annotated[str | None, Header(alias="X-Demo-User")] = None,
) -> CurrentUser:
    settings = get_settings()
    if settings.has_demo_login:
        return _demo_user(x_demo_user)
    kind, _, token = (authorization or "").partition(" ")
    if kind.lower() != "bearer" or not token:
        raise _signed_out()
    return _read(token, settings)


def require_current_user(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
    return user


def _demo_user(said: str | None) -> CurrentUser:
    if not said:
        return DEMO_USER
    try:
        return CurrentUser(id=UUID(said))
    except ValueError as error:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "X-Demo-User must be a UUID"
        ) from error


def _read(token: str, settings: Settings) -> CurrentUser:
    issuer = f"{settings.supabase_url.rstrip('/')}/auth/v1"
    try:
        claims = jwt.decode(
            token,
            _keys(issuer).get_signing_key_from_jwt(token).key,
            algorithms=ALGORITHMS,
            audience="authenticated",
            issuer=issuer,
            options={"require": ["exp", "sub", "aud", "iss"]},
        )
        user_id = UUID(claims["sub"])
    except jwt.PyJWKClientConnectionError as error:
        # Their login may be fine, so they should not be signed out for this.
        log.error("could not fetch Supabase's signing keys")
        raise HTTPException(503, "We can't check your sign-in right now. Try again.") from error
    except (jwt.PyJWTError, ValueError) as error:
        log.info("sign-in refused: %s", type(error).__name__)
        raise _signed_out() from error
    about = claims.get("user_metadata") or {}
    return CurrentUser(id=user_id, name=str(about.get("full_name") or about.get("name") or ""))


@lru_cache
def _keys(issuer: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{issuer}/.well-known/jwks.json", lifespan=600, timeout=5)


def _signed_out() -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in again.")
