import uuid
from collections.abc import Iterable
from datetime import timedelta
from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError

from agara.agent.common import agent_of
from agara.agent.inbound import OPEN, permission, sender_person
from agara.agent.messages import TASK_TYPE, times
from agara.api.deps import DB, Me, mine
from agara.api.media import owned
from agara.api.schemas import (
    AskOut,
    CallOut,
    Home,
    InboundOut,
    InviteOut,
    InviteView,
    NudgeOut,
    PersonIn,
    PersonOut,
    PersonPatch,
    Share,
)
from agara.config import get_settings
from agara.models import (
    OPEN_ASK,
    Agent,
    Ask,
    Call,
    InboundAsk,
    Invite,
    Notification,
    Nudge,
    Permission,
    Person,
    User,
    now,
)
from agara.security import decrypt, new_token, sign_ask_link, token_hash

router = APIRouter(prefix="/api", tags=["people"])
MAX_PEOPLE = 50


def start_url(method: str, phone: str | None, join_url: str | None) -> str | None:
    """The call starter: opens the dialler, a WhatsApp chat or Meet."""
    if method == "meet":
        return join_url
    if phone is None:
        return None
    return f"tel:{phone}" if method == "phone" else f"https://wa.me/{phone[1:]}"


def call_out(call: Call, person: Person) -> CallOut:
    out = CallOut.model_validate(call)
    out.start_url = start_url(call.method, person.phone, call.join_url)
    return out


INVITING = {
    "en": "{name} would like to talk. Pick a time: {url}",
    "hi": "{name} आपसे बात करना चाहते हैं। समय चुनें: {url}",
    "hinglish": "{name} aapse baat karna chahte hain. Time chuniye: {url}",
}


def ask_out(ask: Ask, person: Person, me: User) -> AskOut:
    out = AskOut.model_validate(ask)
    out.person_name = person.name
    if ask.channel == "link" and ask.state == "waiting":
        url = f"{get_settings().public_base_url}/r/{sign_ask_link(ask.id)}"
        # Neutral words only: the user's own message leads when there is one.
        text = (
            f"{ask.message}\n{url}"
            if ask.message
            else (INVITING[person.language].format(name=me.name, url=url))
        )
        number = person.phone[1:] if person.phone else ""
        out.share = Share(url=url, text=text, whatsapp_url=f"https://wa.me/{number}?text={quote(text)}")
    return out


def nudge_out(n: Nudge) -> NudgeOut:
    return NudgeOut(id=n.id, person_id=n.person_id, text=decrypt(n.text_enc), due_at=n.due_at, state=n.state)


async def people_out(db: DB, me: User, people: Iterable[Person]) -> list[PersonOut]:
    people = list(people)
    ids = [p.id for p in people]
    agent = await agent_of(db, me.id)
    muted = set(
        await db.scalars(
            select(Permission.peer_agent_id).where(
                Permission.owner_agent_id == agent.id, Permission.muted, Permission.revoked_at.is_(None)
            )
        )
    )
    asks = {
        a.person_id: a
        for a in await db.scalars(select(Ask).where(Ask.person_id.in_(ids), Ask.state.in_(OPEN_ASK)))
    }
    nudges = {
        n.person_id: n
        for n in await db.scalars(
            select(Nudge).where(Nudge.person_id.in_(ids), Nudge.state == "shown").order_by(Nudge.due_at)
        )
    }
    calls: dict[uuid.UUID, Call] = {}
    for c in await db.scalars(
        select(Call)
        .where(Call.person_id.in_(ids), Call.starts_at > now() - timedelta(minutes=30))
        .order_by(Call.starts_at)
    ):
        calls.setdefault(c.person_id, c)
    out = []
    for p in people:
        o = PersonOut.model_validate(p)
        o.connected, o.muted = p.agent_id is not None, p.agent_id in muted
        o.open_ask = ask_out(asks[p.id], p, me) if p.id in asks else None
        o.nudge = nudge_out(nudges[p.id]) if p.id in nudges else None
        o.next_call = call_out(calls[p.id], p) if p.id in calls else None
        out.append(o)
    return out


@router.get("/home")
async def home(me: Me, db: DB) -> Home:
    """Everything the first screen needs."""
    people = (
        await db.scalars(select(Person).where(Person.owner_id == me.id).order_by(Person.created_at))
    ).all()
    by_id = {p.id: p for p in people}
    waiting = (
        await db.scalars(
            select(InboundAsk)
            .where(
                InboundAsk.owner_id == me.id,
                InboundAsk.state == "input_required",
                InboundAsk.waiting_on == "person",
                InboundAsk.expires_at > now(),
                ~InboundAsk.muted,
            )
            .order_by(InboundAsk.created_at)
        )
    ).all()
    calls = (
        await db.scalars(
            select(Call)
            .where(Call.owner_id == me.id, Call.starts_at > now() - timedelta(days=7))
            .order_by(Call.starts_at)
        )
    ).all()
    ended = [c for c in calls if c.starts_at + timedelta(minutes=c.minutes) <= now()]
    unread = await db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == me.id, Notification.read_at.is_(None))
    )
    return Home(
        people=await people_out(db, me, people),
        waiting_for_you=[await inbound_out(db, w) for w in waiting],
        upcoming=[call_out(c, by_id[c.person_id]) for c in calls if c not in ended],
        did_you_talk=[call_out(c, by_id[c.person_id]) for c in ended if c.talked is None],
        unread=unread or 0,
    )


async def inbound_out(db: DB, row: InboundAsk) -> InboundOut:
    person = await sender_person(db, row)
    return InboundOut(
        id=row.id,
        from_name=person.name if person else "Someone you know",
        person_id=person.id if person else None,
        minutes=row.minutes,
        message=row.message,
        voice_id=row.voice_id,
        options=times(row.options),
        expires_at=row.expires_at,
    )


@router.post("/people", status_code=201)
async def add_person(body: PersonIn, me: Me, db: DB) -> PersonOut:
    count = await db.scalar(select(func.count()).select_from(Person).where(Person.owner_id == me.id))
    if (count or 0) >= MAX_PEOPLE:
        raise HTTPException(422, "This is for the few people closest to you. Remove someone first.")
    await owned(db, me.id, body.photo_id, "photo")
    person = Person(owner_id=me.id, **body.model_dump())
    db.add(person)
    await db.commit()
    return (await people_out(db, me, [person]))[0]


@router.patch("/people/{person_id}")
async def update_person(person_id: uuid.UUID, body: PersonPatch, me: Me, db: DB) -> PersonOut:
    person = await mine(db, Person, person_id, me)
    changes = body.model_dump(exclude_unset=True)
    muted = changes.pop("muted", None)
    if "photo_id" in changes:
        await owned(db, me.id, body.photo_id, "photo")
    for field, value in changes.items():
        if value is not None or field in ("phone", "photo_id"):
            setattr(person, field, value)
    if body.nudges_paused is False:
        person.nudges_resumed_at = now()
    if muted is not None and person.agent_id:
        allowed = await permission(db, (await agent_of(db, me.id)).id, person.agent_id)
        if allowed:
            allowed.muted = muted
    await db.commit()
    return (await people_out(db, me, [person]))[0]


@router.delete("/people/{person_id}", status_code=204)
async def remove_person(person_id: uuid.UUID, me: Me, db: DB) -> None:
    """Removes them, their notes, and their agent's permission to contact mine."""
    person = await mine(db, Person, person_id, me)
    if person.agent_id:
        await _disconnect(db, me, person)
    await db.delete(person)
    await db.commit()


@router.delete("/people/{person_id}/connection", status_code=204)
async def disconnect(person_id: uuid.UUID, me: Me, db: DB) -> None:
    """Withdraw permission but keep the person. Asks go by link from now on."""
    person = await mine(db, Person, person_id, me)
    if person.agent_id:
        await _disconnect(db, me, person)
        person.agent_id = None
        await db.commit()


async def _disconnect(db: DB, me: User, person: Person) -> None:
    agent = await agent_of(db, me.id)
    allowed = await permission(db, agent.id, person.agent_id)
    if allowed:
        allowed.revoked_at = now()
    await db.execute(
        update(InboundAsk)
        .where(
            InboundAsk.owner_id == me.id,
            InboundAsk.from_agent_id == person.agent_id,
            InboundAsk.state.in_(OPEN),
        )
        .values(state="failed", payload=None)
    )


@router.post("/people/{person_id}/invite", status_code=201)
async def invite(person_id: uuid.UUID, me: Me, db: DB) -> InviteOut:
    """A one-time link. Opening it is the only way for a stranger to find a private agent."""
    person = await mine(db, Person, person_id, me)
    if person.agent_id:
        raise HTTPException(409, f"You and {person.name} are already connected.")
    await db.execute(delete(Invite).where(Invite.person_id == person.id, Invite.used_at.is_(None)))
    code = new_token()
    row = Invite(
        code_hash=token_hash(code),
        inviter_id=me.id,
        person_id=person.id,
        expires_at=now() + timedelta(days=7),
    )
    db.add(row)
    await db.commit()
    return InviteOut(url=f"{get_settings().public_base_url}/i/{code}", expires_at=row.expires_at)


async def _live_invite(db: DB, code: str, lock: bool = False) -> Invite:
    row = await db.get(Invite, token_hash(code), with_for_update=lock or None)
    if row is None or row.used_at or row.expires_at <= now():
        raise HTTPException(404, "This invite has been used or has run out. Ask for a new one.")
    return row


@router.get("/invites/{code}")
async def view_invite(code: str, db: DB) -> InviteView:
    row = await _live_invite(db, code)
    return InviteView(from_name=(await db.get_one(User, row.inviter_id)).name)


@router.post("/invites/{code}/accept", status_code=201)
async def accept_invite(code: str, me: Me, db: DB) -> PersonOut:
    """Both sides said yes, so each agent may now send the other one kind of task: arrange a call."""
    row = await _live_invite(db, code, lock=True)
    if row.inviter_id == me.id:
        raise HTTPException(409, "This is your own invite. Send it to the person you want to call.")
    inviter = await db.get_one(User, row.inviter_id)
    theirs, my_agent = await agent_of(db, inviter.id), await agent_of(db, me.id)
    their_person = await db.get_one(Person, row.person_id)
    their_person.agent_id = my_agent.id
    my_person = (
        await db.scalars(select(Person).where(Person.owner_id == me.id, Person.agent_id == theirs.id))
    ).one_or_none()
    if my_person is None:
        my_person = Person(owner_id=me.id, name=inviter.name, timezone=inviter.timezone, agent_id=theirs.id)
        db.add(my_person)
    for owner, peer in ((theirs, my_agent), (my_agent, theirs)):
        existing = (
            await db.scalars(
                select(Permission).where(
                    Permission.owner_agent_id == owner.id,
                    Permission.peer_agent_id == peer.id,
                    Permission.task_type == TASK_TYPE,
                )
            )
        ).one_or_none()
        if existing:
            existing.revoked_at = None
        else:
            db.add(Permission(owner_agent_id=owner.id, peer_agent_id=peer.id, task_type=TASK_TYPE))
    row.used_at = now()
    try:
        await db.commit()
    except IntegrityError as e:
        raise HTTPException(409, "You two are already connected.") from e
    return (await people_out(db, me, [my_person]))[0]


@router.get("/atlas/agents/{handle}")
async def find_agent(handle: str, me: Me, db: DB) -> dict[str, str]:
    """Look up an agent by handle. It answers only for people who approved you and chose `contacts`."""
    found = (
        await db.execute(
            select(Agent, User).join(User, User.id == Agent.user_id).where(User.handle == handle.lower())
        )
    ).one_or_none()
    if found:
        agent, user = found
        if agent.visibility == "contacts" and await permission(db, agent.id, (await agent_of(db, me.id)).id):
            url = f"{get_settings().a2a_base_url}/a2a/{agent.id}/.well-known/agent-card.json"
            return {"name": user.name, "handle": user.handle, "agent_card_url": url}
    raise HTTPException(404, "No agent found.")
