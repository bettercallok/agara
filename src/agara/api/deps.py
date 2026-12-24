import uuid
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from agara.db import get_session
from agara.models import LoginSession, User, now
from agara.security import token_hash

DB = Annotated[AsyncSession, Depends(get_session)]
COOKIE = "agara_session"


def session_token(request: Request) -> str | None:
    """Browsers send the cookie; a phone app sends the same token as a bearer header."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return token if scheme.lower() == "bearer" and token else request.cookies.get(COOKIE)


async def current_user(request: Request, db: DB) -> User:
    token = session_token(request)
    session = await db.get(LoginSession, token_hash(token)) if token else None
    if session is None or session.expires_at <= now():
        raise HTTPException(401, "Please sign in.")
    return await db.get_one(User, session.user_id)


Me = Annotated[User, Depends(current_user)]


async def mine[T](db: AsyncSession, model: type[T], id_: uuid.UUID, me: User) -> T:
    """One of my rows, or 404. Someone else's row looks the same as a missing one."""
    row: Any = await db.get(model, id_)
    if row is None or row.owner_id != me.id:
        raise HTTPException(404, "Not found.")
    return row


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"
