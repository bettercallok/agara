"""The page behind a WhatsApp link. No account: the signed token is the only key."""

import uuid
from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import select

from agara.agent import asks
from agara.agent.messages import times
from agara.api.asks import understand
from agara.api.deps import DB, client_ip
from agara.api.media import serve
from agara.api.schemas import Accepted, LinkView, ReplyIn, ReplyOut, StartIn, SuggestIn
from agara.config import get_settings
from agara.models import Ask, Call, Person, User, now
from agara.ratelimit import limit
from agara.security import read_ask_link

router = APIRouter(prefix="/api/r/{token}", tags=["link page"])
MAX_REPLIES = 8


def _ask_id(token: str) -> uuid.UUID:
    ask_id = read_ask_link(token)
    if ask_id is None:
        raise HTTPException(404, "This link does not work. Ask for a new one.")
    return ask_id


async def _ask(db: DB, token: str, lock: bool = False) -> Ask:
    ask_id = _ask_id(token)
    ask = await asks.locked(db, ask_id) if lock else await db.get(Ask, ask_id)
    if ask is None or ask.channel != "link":
        raise HTTPException(404, "This link does not work. Ask for a new one.")
    return ask


def _is_open(ask: Ask) -> bool:
    return ask.state in ("waiting", "needs_you") and ask.expires_at > now()


@router.get("")
async def view(token: str, db: DB) -> LinkView:
    ask = await _ask(db, token)
    asker, person = await db.get_one(User, ask.owner_id), await db.get_one(Person, ask.person_id)
    out = LinkView(
        from_name=asker.name,
        has_photo=False,
        has_voice=False,
        message="",
        language=person.language,
        timezone=person.timezone,
        minutes=ask.minutes,
        state="closed",
        method=ask.method,
    )
    call = (await db.scalars(select(Call).where(Call.ask_id == ask.id))).one_or_none()
    if call and call.starts_at + timedelta(minutes=call.minutes) > now():
        out.state, out.start, out.method, out.join_url = "booked", call.starts_at, call.method, call.join_url
    elif _is_open(ask):
        out.state = "open" if ask.state == "waiting" else "sent"
        out.options = [o for o in times(ask.options) if o > now()] if out.state == "open" else []
        out.message, out.has_voice = ask.message, ask.voice_id is not None
        out.can_type = get_settings().anthropic_api_key is not None and ask.replies < MAX_REPLIES
    out.has_photo = out.state != "closed" and asker.photo_id is not None
    return out


@router.get("/photo")
async def photo(token: str, db: DB) -> Response:
    ask = await _ask(db, token)
    if not _is_open(ask) and ask.state != "booked":
        raise HTTPException(404)
    return await serve(db, (await db.get_one(User, ask.owner_id)).photo_id)


@router.get("/voice")
async def voice(token: str, db: DB) -> Response:
    ask = await _ask(db, token)
    if not _is_open(ask):
        raise HTTPException(404)
    return await serve(db, ask.voice_id)


@router.post("/accept")
async def accept(token: str, body: StartIn, db: DB) -> Accepted:
    return Accepted(booked=await asks.link_accept(db, await _ask(db, token, lock=True), body.start))


@router.post("/reply")
async def reply(token: str, body: ReplyIn, request: Request, db: DB) -> ReplyOut:
    """Read a reply in the person's own words. They confirm it with one tap afterwards."""
    limit(f"reply:{client_ip(request)}", 30, 3600)
    ask = await _ask(db, token, lock=True)
    if ask.state != "waiting" or not _is_open(ask) or ask.replies >= MAX_REPLIES:
        return ReplyOut(intent="unclear")
    person = await db.get_one(Person, ask.person_id)
    ask.replies += 1
    options, tz = times(ask.options), person.timezone
    await db.commit()  # do not hold the row while the model reads
    return await understand(body.text, options, tz)


@router.post("/suggest", status_code=204)
async def suggest(token: str, body: SuggestIn, db: DB) -> None:
    """Send other times, or just words, to the asker."""
    if not body.windows and not body.words.strip():
        raise HTTPException(422, "Say something or give a time.")
    ask = await _ask(db, token, lock=True)
    await asks.link_suggest(db, ask, [w.window() for w in body.windows], body.words.strip())


@router.post("/decline", status_code=204)
async def decline(token: str, db: DB) -> None:
    await asks.link_decline(db, await _ask(db, token, lock=True))
