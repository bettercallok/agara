"""The receiving agent: check an ask against its person's time and wait for their answer.

Everything another agent sends is treated as information. Fields are validated, words are only shown.
"""

import logging
import uuid
from datetime import datetime, timedelta

import httpx
from a2a.helpers import get_data_parts, get_message_text
from a2a.types.a2a_pb2 import Message
from a2a.utils.errors import InvalidParamsError, TaskNotFoundError, UnsupportedOperationError
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from agara.agent.common import AskError, availability, clip, notify, still_free, when
from agara.agent.messages import (
    TASK_TYPE,
    CallAccept,
    CallAsk,
    CallConfirm,
    CallCounter,
    ToRecipient,
    iso,
    times,
)
from agara.cal import client as calendar
from agara.config import get_settings
from agara.files import VOICE_TYPES, check_voice
from agara.gateway import client as a2a_client
from agara.matching import Window, intersect, nearby, pick
from agara.models import Agent, CalendarAccount, Call, InboundAsk, Media, Permission, Person, User, now

log = logging.getLogger(__name__)
OPEN = ("input_required", "working")


async def permission(db: AsyncSession, owner: uuid.UUID, peer: uuid.UUID) -> Permission | None:
    return (
        await db.scalars(
            select(Permission).where(
                Permission.owner_agent_id == owner,
                Permission.peer_agent_id == peer,
                Permission.task_type == TASK_TYPE,
                Permission.revoked_at.is_(None),
            )
        )
    ).one_or_none()


async def locked(db: AsyncSession, inbound_id: uuid.UUID) -> InboundAsk | None:
    query = select(InboundAsk).where(InboundAsk.id == inbound_id).with_for_update()
    return (await db.scalars(query, execution_options={"populate_existing": True})).one_or_none()


async def task_for(db: AsyncSession, task_id: str, owner_agent: uuid.UUID, caller: uuid.UUID) -> InboundAsk:
    """The task, only if the caller created it with this agent."""
    try:
        row = await locked(db, uuid.UUID(task_id))
    except ValueError:
        row = None
    agent = await db.get(Agent, owner_agent)
    if row is None or agent is None or row.from_agent_id != caller or row.owner_id != agent.user_id:
        raise TaskNotFoundError
    return row


async def receive(
    db: AsyncSession,
    owner_agent: uuid.UUID,
    caller: uuid.UUID,
    message: Message,
    push: tuple[str, str] | None,
) -> InboundAsk:
    """Handle one A2A message from another agent."""
    allowed = await permission(db, owner_agent, caller)
    if allowed is None:
        raise UnsupportedOperationError("This agent does not take asks from you.")
    data = get_data_parts(message.parts)
    try:
        payload = ToRecipient.validate_python(data[0] if data else None)
    except ValidationError as e:
        raise InvalidParamsError("Expected one call_ask or call_confirm data part.") from e

    if message.task_id:
        row = await task_for(db, message.task_id, owner_agent, caller)
        if row.state not in OPEN:
            raise UnsupportedOperationError("This task is closed.")
        if isinstance(payload, CallConfirm):
            await _confirmed(db, row, payload)
        else:
            row.minutes = payload.minutes
            row.expires_at = _expiry(payload)
            row.reminded_at = None
            await _offer(db, row, [w.window() for w in payload.windows])
    elif isinstance(payload, CallAsk):
        row = await _new(db, owner_agent, caller, message, payload, allowed.muted, push)
    else:
        raise InvalidParamsError("call_confirm needs a task.")
    await db.commit()
    return row


def _expiry(payload: CallAsk) -> datetime:
    return min(payload.expires, now() + timedelta(hours=get_settings().ask_ttl_hours))


async def _new(
    db: AsyncSession,
    owner_agent: uuid.UUID,
    caller: uuid.UUID,
    message: Message,
    payload: CallAsk,
    muted: bool,
    push: tuple[str, str] | None,
) -> InboundAsk:
    agent = await db.get_one(Agent, owner_agent, with_for_update={"key_share": True})  # one at a time
    mine = select(InboundAsk).where(InboundAsk.from_agent_id == caller, InboundAsk.owner_id == agent.user_id)
    if not message.message_id or len(message.message_id) > 64:
        raise InvalidParamsError("message_id is required, up to 64 characters.")
    seen = (await db.scalars(mine.where(InboundAsk.message_id == message.message_id))).one_or_none()
    if seen:  # a retry of a message we already have
        return seen
    recent = await db.scalar(
        select(func.count()).select_from(
            mine.where(InboundAsk.created_at > now() - timedelta(days=1)).subquery()
        )
    )
    waiting = (await db.scalars(mine.where(InboundAsk.state.in_(OPEN)).limit(1))).first()
    if waiting or recent >= get_settings().max_asks_per_day:
        raise UnsupportedOperationError("Too many asks. Try again later.")

    row = InboundAsk(
        id=uuid.uuid4(),
        context_id=(message.context_id or uuid.uuid4().hex)[:64],
        message_id=message.message_id,
        owner_id=agent.user_id,
        from_agent_id=caller,
        state="input_required",
        minutes=payload.minutes,
        message=get_message_text(message)[:1000],
        windows=[],
        muted=muted,
        expires_at=_expiry(payload),
        voice_id=await _keep_voice(db, agent.user_id, message),
    )
    if push:
        url, token = push
        # Our server calls this address, so for now it may only be another agent we host.
        if not url.startswith(f"{get_settings().a2a_base_url}/a2a/callbacks/"):
            raise InvalidParamsError("Push address not allowed.")
        row.push_url, row.push_token = url, token
    db.add(row)
    await db.flush()
    await _offer(db, row, [w.window() for w in payload.windows])
    return row


async def _keep_voice(db: AsyncSession, owner_id: uuid.UUID, message: Message) -> uuid.UUID | None:
    for part in message.parts:
        if part.WhichOneof("content") == "raw" and part.media_type in VOICE_TYPES:
            try:
                check_voice(part.raw, part.media_type)
            except ValueError:
                return None
            media = Media(owner_id=owner_id, kind="voice", mime=part.media_type, data=part.raw)
            db.add(media)
            await db.flush()
            return media.id
    return None


async def _offer(db: AsyncSession, row: InboundAsk, windows: list[Window]) -> None:
    """Match. A fit goes to the person; otherwise the asker is offered nearby times first."""
    t = now()
    windows = clip(windows, t)
    user = await db.get_one(User, row.owner_id)
    row.windows = [w.to_json() for w in windows]
    row.state, row.waiting_on, row.payload, row.agreed, row.options = "input_required", "person", None, [], []
    if not windows:
        row.state = "failed"
        return
    until = min(windows[-1].end + timedelta(days=3), t + timedelta(days=14))
    free = await availability(db, user, clip([Window(t, until)], t)[0].start, until)
    row.options = iso(pick(intersect(windows, free), row.minutes, user.timezone))
    if row.options:
        if not row.muted:
            name = await sender_name(db, row)
            notify(
                db, user.id, "ask_received", f"{name} would like to talk. Pick a time that suits you.", row.id
            )
    elif near := nearby(windows, free, row.minutes):
        row.waiting_on = "peer"
        row.payload = CallCounter(starts=near, by_person=False).model_dump(mode="json")
    else:
        row.state = "failed"


async def sender_person(db: AsyncSession, row: InboundAsk) -> Person | None:
    return (
        await db.scalars(
            select(Person).where(Person.owner_id == row.owner_id, Person.agent_id == row.from_agent_id)
        )
    ).one_or_none()


async def sender_name(db: AsyncSession, row: InboundAsk) -> str:
    """The name this person uses for the sender, not one the sender chose."""
    person = await sender_person(db, row)
    return person.name if person else "Someone you know"


async def _confirmed(db: AsyncSession, row: InboundAsk, payload: CallConfirm) -> None:
    if payload.start not in times(row.agreed):
        raise InvalidParamsError("Nobody here agreed to that time.")
    person = await sender_person(db, row)
    if person is None:
        raise UnsupportedOperationError("This agent does not take asks from you.")
    row.state, row.payload = "completed", payload.model_dump(mode="json")
    db.add(
        Call(
            owner_id=row.owner_id,
            person_id=person.id,
            inbound_ask_id=row.id,
            starts_at=payload.start,
            minutes=row.minutes,
            method=payload.method,
            join_url=payload.join_url,
        )
    )
    user = await db.get_one(User, row.owner_id)
    notify(
        db,
        user.id,
        "call_booked",
        f"You and {person.name} are set for {when(payload.start, user.timezone)}.",
        row.id,
    )
    account = await db.get(CalendarAccount, user.id)
    if account and not account.needs_reconnect:
        await calendar.create_event(user.id, f"Call with {person.name}", payload.start, row.minutes, False)


# What the person can do


def _answerable(row: InboundAsk) -> None:
    if row.state != "input_required" or row.waiting_on != "person" or row.expires_at <= now():
        raise AskError("This ask is not waiting for you any more.")


async def accept(db: AsyncSession, row: InboundAsk, start: datetime) -> bool:
    """True if the yes was sent on. False if the time was just taken and there are fresh options."""
    _answerable(row)
    if start not in times(row.options):
        raise AskError("That time is not one of the options.")
    free = start > now() and await still_free(db, row.owner_id, start, row.minutes)
    if free:
        row.state, row.agreed = "working", iso([start])
        row.payload = CallAccept(start=start).model_dump(mode="json")
    else:
        await _offer(db, row, [Window.from_json(w) for w in row.windows])
    await _commit_and_push(db, row)
    return free


async def suggest(db: AsyncSession, row: InboundAsk, windows: list[Window], words: str) -> None:
    _answerable(row)
    user = await db.get_one(User, row.owner_id)
    starts = pick(clip(windows, now()), row.minutes, user.timezone)
    row.waiting_on, row.agreed = "peer", iso(starts)
    row.payload = CallCounter(starts=starts, by_person=True, words=words).model_dump(mode="json")
    await _commit_and_push(db, row)


async def decline(db: AsyncSession, row: InboundAsk) -> None:
    _answerable(row)
    row.state, row.payload = "rejected", None  # no reason is ever sent
    await _commit_and_push(db, row)


async def _commit_and_push(db: AsyncSession, row: InboundAsk) -> None:
    await db.commit()  # the asker's agent reads this task while we push, so save and unlock first
    await push(row)
    await db.refresh(row)


async def push(row: InboundAsk) -> None:
    """Tell the asker's agent that something changed. If this is lost, its worker polls."""
    if not row.push_url:
        return
    try:
        async with a2a_client.http_client_factory(timeout=60) as http:
            response = await http.post(
                row.push_url,
                json={"statusUpdate": {"taskId": str(row.id), "contextId": row.context_id}},
                headers={"X-A2A-Notification-Token": row.push_token or ""},
            )
            response.raise_for_status()
    except httpx.HTTPError as e:
        log.warning("push not delivered: %s", type(e).__name__)
