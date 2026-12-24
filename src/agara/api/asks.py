import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from agara.agent import ai, asks, inbound
from agara.agent.messages import WindowIn, times
from agara.api.deps import DB, Me, mine
from agara.api.media import owned
from agara.api.people import ask_out, inbound_out
from agara.api.schemas import (
    Accepted,
    AskIn,
    AskOut,
    DraftIn,
    DraftOut,
    InboundOut,
    ReplyIn,
    ReplyOut,
    StartIn,
    SuggestIn,
)
from agara.models import Ask, InboundAsk, Person, User, now
from agara.ratelimit import limit

router = APIRouter(prefix="/api", tags=["asks"])
AI_OFF = "I can't read free text right now. Pick the times yourself."


async def understand(text: str, options: list[datetime], tz: str) -> ReplyOut:
    """Read a reply in someone's own words. Used in the app and on the link page."""
    t = now()
    try:
        read = await ai.read_reply(text, options, tz, t)
    except ai.AIUnavailable:
        return ReplyOut(intent="unclear")
    if read.intent == "accept" and read.option and 1 <= read.option <= len(options):
        return ReplyOut(intent="accept", start=options[read.option - 1])
    if read.intent == "suggest" and (windows := ai.to_windows(read.windows, tz, t)):
        return ReplyOut(intent="suggest", windows=[WindowIn(start=w.start, end=w.end) for w in windows])
    return ReplyOut(intent="decline" if read.intent == "decline" else "unclear")


@router.post("/asks/draft")
async def draft(body: DraftIn, me: Me, db: DB) -> DraftOut:
    """Turn "ask Maa for a call thursday after dinner" into times and a message to check and send."""
    person = await mine(db, Person, body.person_id, me)
    limit(f"ai:{me.id}", 30, 3600)
    t = now()
    try:
        d = await ai.draft_ask(body.text, person.name, person.language, me.timezone, t)
    except ai.AIUnavailable as e:
        raise HTTPException(503, AI_OFF) from e
    windows = [WindowIn(start=w.start, end=w.end) for w in ai.to_windows(d.windows, me.timezone, t)]
    return DraftOut(
        message=d.message[:1000], windows=windows, minutes=min(max(d.minutes, 5), 120) if d.minutes else None
    )


@router.post("/asks", status_code=201)
async def send_ask(body: AskIn, me: Me, db: DB) -> AskOut:
    person = await mine(db, Person, body.person_id, me)
    await owned(db, me.id, body.voice_id, "voice")
    ask = await asks.create(
        db,
        me,
        person,
        minutes=body.minutes,
        message=body.message.strip(),
        voice_id=body.voice_id,
        windows=[w.window() for w in body.windows] if body.windows else None,
        method=body.method or person.call_method,
    )
    return ask_out(ask, person, me)


@router.get("/asks")
async def list_asks(me: Me, db: DB) -> list[AskOut]:
    rows = await db.execute(
        select(Ask, Person)
        .join(Person, Person.id == Ask.person_id)
        .where(Ask.owner_id == me.id)
        .order_by(Ask.created_at.desc())
        .limit(50)
    )
    return [ask_out(a, p, me) for a, p in rows]


async def _my_ask(db: DB, ask_id: uuid.UUID, me: User) -> tuple[Ask, Person]:
    ask = await asks.locked(db, ask_id)
    if ask is None or ask.owner_id != me.id:
        raise HTTPException(404, "Not found.")
    return ask, await db.get_one(Person, ask.person_id)


@router.get("/asks/{ask_id}")
async def get_ask(ask_id: uuid.UUID, me: Me, db: DB) -> AskOut:
    ask = await mine(db, Ask, ask_id, me)
    return ask_out(ask, await db.get_one(Person, ask.person_id), me)


@router.post("/asks/{ask_id}/approve")
async def approve(ask_id: uuid.UUID, body: StartIn, me: Me, db: DB) -> AskOut:
    """Say yes to a time the other side proposed."""
    ask, person = await _my_ask(db, ask_id, me)
    await asks.approve(db, ask, body.start)
    return ask_out(ask, person, me)


@router.post("/asks/{ask_id}/cancel")
async def cancel(ask_id: uuid.UUID, me: Me, db: DB) -> AskOut:
    ask, person = await _my_ask(db, ask_id, me)
    await asks.cancel(db, ask)
    return ask_out(ask, person, me)


# Asks that other people's agents sent to mine


async def _to_me(db: DB, inbound_id: uuid.UUID, me: User, lock: bool = True) -> InboundAsk:
    row = await inbound.locked(db, inbound_id) if lock else await db.get(InboundAsk, inbound_id)
    if row is None or row.owner_id != me.id:
        raise HTTPException(404, "Not found.")
    return row


@router.get("/inbox/{inbound_id}")
async def get_inbound(inbound_id: uuid.UUID, me: Me, db: DB) -> InboundOut:
    return await inbound_out(db, await _to_me(db, inbound_id, me, lock=False))


@router.post("/inbox/{inbound_id}/accept")
async def accept(inbound_id: uuid.UUID, body: StartIn, me: Me, db: DB) -> Accepted:
    """`booked` is false if the time was just taken, or if the other side has yet to confirm."""
    row = await _to_me(db, inbound_id, me)
    await inbound.accept(db, row, body.start)
    return Accepted(booked=row.state == "completed")


@router.post("/inbox/{inbound_id}/reply")
async def reply(inbound_id: uuid.UUID, body: ReplyIn, me: Me, db: DB) -> ReplyOut:
    """Read a reply. This changes nothing; the person confirms with accept, suggest or decline."""
    row = await _to_me(db, inbound_id, me, lock=False)
    limit(f"ai:{me.id}", 30, 3600)
    return await understand(body.text, times(row.options), me.timezone)


@router.post("/inbox/{inbound_id}/suggest", status_code=204)
async def suggest(inbound_id: uuid.UUID, body: SuggestIn, me: Me, db: DB) -> None:
    row = await _to_me(db, inbound_id, me)
    await inbound.suggest(db, row, [w.window() for w in body.windows], body.words)


@router.post("/inbox/{inbound_id}/decline", status_code=204)
async def decline(inbound_id: uuid.UUID, me: Me, db: DB) -> None:
    await inbound.decline(db, await _to_me(db, inbound_id, me))
