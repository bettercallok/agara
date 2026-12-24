import re
import secrets
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from agara.api.deps import COOKIE, DB, client_ip, session_token
from agara.api.schemas import SignedIn, SignIn, SignUp
from agara.config import get_settings
from agara.models import Agent, LoginSession, User, now
from agara.ratelimit import limit
from agara.security import hash_password, new_token, token_hash, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/signup", status_code=201)
async def sign_up(body: SignUp, request: Request, response: Response, db: DB) -> SignedIn:
    limit(f"signup:{client_ip(request)}", 10, 3600)
    base = re.sub(r"[^a-z0-9]", "", body.name.lower())[:20] or "friend"
    user = User(
        email=body.email,
        name=body.name,
        timezone=body.timezone,
        handle=f"{base}-{secrets.token_hex(3)}",
        password_hash=await run_in_threadpool(hash_password, body.password),
    )
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as e:
        raise HTTPException(409, "There is already an account with this email.") from e
    db.add(Agent(user_id=user.id))
    return await _start(db, user, response)


@router.post("/login")
async def sign_in(body: SignIn, request: Request, response: Response, db: DB) -> SignedIn:
    limit(f"login:{client_ip(request)}", 30, 900)
    limit(f"login:{body.email}", 10, 900)
    user = (await db.scalars(select(User).where(User.email == body.email))).one_or_none()
    stored = user.password_hash if user else None
    if not await run_in_threadpool(verify_password, stored, body.password) or user is None:
        raise HTTPException(401, "That email and password do not match.")
    return await _start(db, user, response)


@router.post("/logout", status_code=204)
async def sign_out(request: Request, response: Response, db: DB) -> None:
    if token := session_token(request):
        await db.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash(token)))
        await db.commit()
    response.delete_cookie(COOKIE)


async def _start(db: DB, user: User, response: Response) -> SignedIn:
    token, life = new_token(), timedelta(days=get_settings().session_days)
    db.add(LoginSession(token_hash=token_hash(token), user_id=user.id, expires_at=now() + life))
    await db.commit()
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(life.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=get_settings().public_base_url.startswith("https://"),
    )
    return SignedIn(token=token)
