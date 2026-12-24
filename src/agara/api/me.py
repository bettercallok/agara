from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, select, update

from agara.agent.common import agent_of
from agara.api.deps import DB, Me
from agara.api.media import owned
from agara.api.schemas import Hours, MeIn, MeOut, NotificationOut
from agara.cal.google import AUTH_URL, SCOPES, Google, NeedsReconnect
from agara.config import get_settings
from agara.models import CalendarAccount, CallHours, Notification, User, now
from agara.security import decrypt, encrypt, issue_jwt, read_jwt

router = APIRouter(prefix="/api", tags=["me"])


async def _out(db: DB, me: User) -> MeOut:
    settings = get_settings()
    hours = await db.scalars(
        select(CallHours)
        .where(CallHours.user_id == me.id)
        .order_by(CallHours.weekday, CallHours.start_minute)
    )
    account = await db.get(CalendarAccount, me.id)
    out = MeOut.model_validate(me)
    out.call_hours = [Hours.model_validate(h) for h in hours]
    out.visibility = (await agent_of(db, me.id)).visibility
    out.ai = settings.anthropic_api_key is not None
    if not settings.google_enabled:
        out.calendar = "unavailable"
    elif account:
        out.calendar = "needs_reconnect" if account.needs_reconnect else "on"
    return out


@router.get("/me")
async def get_me(me: Me, db: DB) -> MeOut:
    return await _out(db, me)


@router.patch("/me")
async def update_me(body: MeIn, me: Me, db: DB) -> MeOut:
    changes = body.model_dump(exclude_unset=True)
    if "photo_id" in changes:
        await owned(db, me.id, body.photo_id, "photo")
        me.photo_id = body.photo_id
    me.name = body.name or me.name
    me.timezone = body.timezone or me.timezone
    if body.visibility:
        (await agent_of(db, me.id)).visibility = body.visibility
    await db.commit()
    return await _out(db, me)


@router.put("/me/call-hours")
async def set_call_hours(body: list[Hours], me: Me, db: DB) -> MeOut:
    if len(body) > 50 or any(h.start_minute >= h.end_minute for h in body):
        raise HTTPException(422, "Each window must end after it starts.")
    await db.execute(delete(CallHours).where(CallHours.user_id == me.id))
    db.add_all(CallHours(user_id=me.id, **h.model_dump()) for h in body)
    await db.commit()
    return await _out(db, me)


@router.get("/notifications")
async def notifications(me: Me, db: DB) -> list[NotificationOut]:
    rows = await db.scalars(
        select(Notification)
        .where(Notification.user_id == me.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
    )
    return [NotificationOut.model_validate(r) for r in rows]


@router.post("/notifications/read", status_code=204)
async def mark_read(me: Me, db: DB) -> None:
    await db.execute(
        update(Notification)
        .where(Notification.user_id == me.id, Notification.read_at.is_(None))
        .values(read_at=now())
    )
    await db.commit()


def _redirect_uri() -> str:
    return f"{get_settings().public_base_url}/api/calendar/callback"


@router.post("/calendar/connect")
async def connect_calendar(me: Me) -> dict[str, str]:
    settings = get_settings()
    if not settings.google_enabled:
        raise HTTPException(503, "Google Calendar is not set up on this server.")
    query = urlencode(
        {
            "client_id": settings.google_client_id,
            "redirect_uri": _redirect_uri(),
            "response_type": "code",
            "scope": " ".join(SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "state": issue_jwt("google-state", str(me.id), "google", minutes=10),
        }
    )
    return {"url": f"{AUTH_URL}?{query}"}


@router.get("/calendar/callback", include_in_schema=False)
async def calendar_callback(me: Me, db: DB, state: str, code: str | None = None) -> RedirectResponse:
    if read_jwt("google-state", state, "google") != str(me.id):
        raise HTTPException(400, "This link is out of date. Connect your calendar again.")
    if code is None:  # they said no on Google's page
        return RedirectResponse("/")
    try:
        tokens = await Google().exchange_code(code, _redirect_uri())
    except (httpx.HTTPError, NeedsReconnect) as e:
        raise HTTPException(502, "Google did not accept that. Connect your calendar again.") from e
    if "refresh_token" not in tokens or not set(SCOPES) <= set(tokens.get("scope", "").split()):
        raise HTTPException(400, "Both calendar permissions are needed. Connect your calendar again.")
    account = await db.get(CalendarAccount, me.id)
    if account is None:
        account = CalendarAccount(user_id=me.id)
        db.add(account)
    account.refresh_token_enc = encrypt(tokens["refresh_token"])
    account.needs_reconnect, account.calendar_id = False, None
    await db.commit()
    return RedirectResponse("/")


@router.delete("/calendar", status_code=204)
async def disconnect_calendar(me: Me, db: DB) -> None:
    account = await db.get(CalendarAccount, me.id)
    if account is None:
        return
    token = decrypt(account.refresh_token_enc)
    await db.delete(account)
    await db.commit()
    try:
        await Google().revoke(token)
    except httpx.HTTPError as e:
        raise HTTPException(502, "Removed here, but Google could not be told. Remove it there too.") from e
