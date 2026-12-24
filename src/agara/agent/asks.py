"""The asker's agent: send an ask, follow it, and book the call.

Every change happens under a row lock on the ask. The other agent never touches this row, so holding
the lock while talking to it cannot deadlock.
"""

import logging
import uuid
from datetime import datetime, timedelta

from a2a.types.a2a_pb2 import Task
from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from agara.agent.common import (
    AskError,
    agent_of,
    availability,
    clip,
    notify,
    still_free,
    when,
    without_busy,
)
from agara.agent.messages import CallAccept, CallAsk, CallConfirm, CallCounter, ToAsker, WindowIn, iso, times
from agara.cal import client as calendar
from agara.config import get_settings
from agara.gateway.client import Peer, Refused, Unreachable, Voice, payload_of, state_of
from agara.matching import WeeklyHours, Window, expand_hours, fits, intersect, nearby, pick
from agara.models import OPEN_ASK, Ask, CalendarAccount, Call, Media, Nudge, Person, User, now

log = logging.getLogger(__name__)

# Without an agent we do not know their call hours, so never offer the middle of their night.
POLITE_HOURS = [WeeklyHours(d, 8 * 60, 22 * 60) for d in range(7)]


async def locked(db: AsyncSession, ask_id: uuid.UUID, skip: bool = False) -> Ask | None:
    query = select(Ask).where(Ask.id == ask_id).with_for_update(skip_locked=skip)
    return (await db.scalars(query, execution_options={"populate_existing": True})).one_or_none()


async def create(
    db: AsyncSession,
    user: User,
    person: Person,
    *,
    minutes: int,
    windows: list[Window] | None,
    message: str,
    voice_id: uuid.UUID | None,
    method: str,
) -> Ask:
    t = now()
    if windows is None:  # the one-tap "Call Maa this week"
        free = await availability(db, user, t + timedelta(hours=1), t + timedelta(days=7))
    else:
        free = await without_busy(db, user.id, clip(windows, t))
    free = [w for w in free if w.end - w.start >= timedelta(minutes=minutes)]
    if not free:
        raise AskError("You have no free time long enough for this call then. Try other times.", 422)

    ask = Ask(
        owner_id=user.id,
        person_id=person.id,
        channel="agent" if person.agent_id else "link",
        minutes=minutes,
        message=message,
        voice_id=voice_id,
        method=method,
        windows=[w.to_json() for w in free],
        expires_at=_expiry(free, minutes),
    )
    name = person.name
    acted = update(Nudge).where(Nudge.person_id == person.id, Nudge.state == "shown").values(state="acted")
    db.add(ask)
    try:
        await db.execute(acted)
        await db.commit()  # the other agent may answer at once, so the ask has to exist first
    except IntegrityError as e:
        await db.rollback()
        raise AskError(f"You already have an open ask to {name}.") from e

    ask = await locked(db, ask.id)
    if ask.channel == "agent":
        await _send(db, ask, message_id=str(ask.id))
    else:
        await _offer_on_link(ask, person, t)
    await db.commit()
    return ask


def _expiry(windows: list[Window], minutes: int) -> datetime:
    last_start = max(w.end for w in windows) - timedelta(minutes=minutes)
    return min(now() + timedelta(hours=get_settings().ask_ttl_hours), last_start)


async def _offer_on_link(ask: Ask, person: Person, t: datetime) -> None:
    offered = [Window.from_json(w) for w in ask.windows]
    polite = expand_hours(POLITE_HOURS, person.timezone, t, t + timedelta(days=14))
    ask.options = iso(pick(intersect(offered, polite), ask.minutes, person.timezone))
    if not ask.options:
        _propose(ask, nearby(offered, clip(polite, t), ask.minutes), by_person=False)


def _propose(ask: Ask, starts: list[datetime], by_person: bool, words: str = "") -> None:
    ask.state = "needs_you"
    ask.proposal = {"starts": iso(starts), "by_person": by_person}
    if words:
        ask.reply_text = words


async def _peer(db: AsyncSession, ask: Ask) -> Peer | None:
    person = await db.get_one(Person, ask.person_id)
    if person.agent_id is None:
        return None
    return Peer((await agent_of(db, ask.owner_id)).id, person.agent_id)


async def _send(db: AsyncSession, ask: Ask, message_id: str | None = None) -> None:
    """Send or resend the ask. If the agent is briefly unreachable the worker tries again."""
    peer = await _peer(db, ask)
    if peer is None:
        return _fail(db, ask, "did not go through")
    voice = None
    if ask.voice_id and not ask.task_id:
        found = await db.execute(select(Media.data, Media.mime).where(Media.id == ask.voice_id))
        voice = next((Voice(data, mime) for data, mime in found), None)
    payload = CallAsk(
        minutes=ask.minutes,
        expires=ask.expires_at,
        windows=[WindowIn(start=w.start, end=w.end) for w in map(Window.from_json, ask.windows[:60])],
    )
    try:
        task = await peer.send(
            payload,
            message_id=message_id or uuid.uuid4().hex,
            ask_id=ask.id,
            task_id=ask.task_id,
            text=ask.message,
            voice=voice,
        )
    except Refused as e:
        log.info("ask refused: %s", e)
        return _fail(db, ask, "did not go through")
    except Unreachable as e:
        log.warning("ask not delivered yet: %s", e)
        return
    ask.task_id = task.id
    ask.state, ask.proposal = "waiting", None
    await _apply(db, ask, task)


def _fail(db: AsyncSession, ask: Ask, why: str) -> None:
    ask.state, ask.proposal = "failed", None
    notify(db, ask.owner_id, "ask_failed", f"Your ask {why}.", ask.id)


async def sync(db: AsyncSession, ask_id: uuid.UUID, skip: bool = False) -> None:
    """Catch up with the other agent. Called on a push, and by the worker in case a push was lost."""
    ask = await locked(db, ask_id, skip)
    if ask is None or ask.channel != "agent":
        return
    if ask.task_id is None:
        if ask.state == "waiting":
            await _send(db, ask, message_id=str(ask.id))
    elif peer := await _peer(db, ask):
        try:
            await _apply(db, ask, await peer.get_task(ask.task_id))
        except Refused:
            if ask.state in OPEN_ASK:
                _fail(db, ask, "did not go through")
        except Unreachable as e:
            log.warning("could not sync ask: %s", e)
    ask.synced_at = now()
    await db.commit()


async def _apply(db: AsyncSession, ask: Ask, task: Task) -> None:
    """Bring our side in line with the task. Safe to repeat."""
    state = state_of(task)
    if ask.state not in OPEN_ASK:
        if ask.state != "booked" and state in ("working", "input_required"):
            await _cancel_task(db, ask)  # we gave up on it, so the other side should too
        return
    person = await db.get_one(Person, ask.person_id)
    try:
        data = payload_of(task) if state in ("working", "input_required") else None
        payload = ToAsker.validate_python(data) if data else None
    except ValidationError:
        log.warning("ignored a malformed status from another agent")
        return

    if state == "completed":
        try:
            done = CallConfirm.model_validate(payload_of(task))
        except ValidationError:
            return _fail(db, ask, "did not go through")
        await _book(db, ask, person, done.start, done.method, done.join_url)
    elif state == "rejected":
        ask.state = "declined"
        notify(
            db,
            ask.owner_id,
            "ask_declined",
            f"The call with {person.name} didn't work out this time.",
            ask.id,
        )
    elif state in ("failed", "canceled"):
        _fail(db, ask, f"to {person.name} ran out before a time was found")
    elif isinstance(payload, CallAccept):
        await _confirm(db, ask, person, payload.start)
    elif isinstance(payload, CallCounter):
        proposal = {"starts": iso(payload.starts), "by_person": payload.by_person}
        if ask.proposal != proposal:
            _propose(ask, payload.starts, payload.by_person, payload.words)
            _notify_proposal(db, ask, person)


def _notify_proposal(db: AsyncSession, ask: Ask, person: Person) -> None:
    if ask.proposal["by_person"]:
        text = f"{person.name} answered. Take a look."
    else:
        text = f"No time fits for {person.name} yet. Would a nearby time work for you?"
    notify(db, ask.owner_id, "ask_needs_you", text, ask.id)


async def _confirm(db: AsyncSession, ask: Ask, person: Person, start: datetime) -> None:
    """The other person said yes. Recheck our side, then book both or offer the next time that fits."""
    offered = [Window.from_json(w) for w in ask.windows]
    if not fits(start, ask.minutes, offered) or not await still_free(db, ask.owner_id, start, ask.minutes):
        return await _reoffer(db, ask, person)
    method, url, event_id = await _set_up(db, ask, person, start)
    peer = await _peer(db, ask)
    try:
        task = await peer.send(
            CallConfirm(start=start, method=method, join_url=url),
            message_id=uuid.uuid4().hex,
            ask_id=ask.id,
            task_id=ask.task_id,
        )
    except Refused:  # so nothing is booked on that side
        if event_id:
            await calendar.cancel_event(ask.owner_id, event_id)
        return _fail(db, ask, f"to {person.name} did not go through")
    except Unreachable as e:
        # It may have arrived. The worker asks for the task again and finishes from there.
        log.warning("confirm not acknowledged yet: %s", e)
        return
    await _apply(db, ask, task)


async def _set_up(db: AsyncSession, ask: Ask, person: Person, start: datetime):
    """Add the call to the asker's calendar and make the Meet link. Without a link, fall back to phone.

    Kept on the ask, so a retry of the same time does not add the event twice.
    """
    if ask.setup and ask.setup["start"] == start.isoformat():
        return ask.setup["method"], ask.setup["url"], ask.setup["event_id"]
    event = (
        await calendar.create_event(
            ask.owner_id, f"Call with {person.name}", start, ask.minutes, ask.method == "meet"
        )
        if await _has_calendar(db, ask.owner_id)
        else {"event_id": None, "meet_url": None}
    )
    method = "phone" if ask.method == "meet" and not event["meet_url"] else ask.method
    ask.setup = {
        "start": start.isoformat(),
        "method": method,
        "url": event["meet_url"],
        "event_id": event["event_id"],
    }
    return method, event["meet_url"], event["event_id"]


async def _has_calendar(db: AsyncSession, user_id: uuid.UUID) -> bool:
    account = await db.get(CalendarAccount, user_id)
    return account is not None and not account.needs_reconnect


async def _reoffer(db: AsyncSession, ask: Ask, person: Person) -> None:
    free = await without_busy(db, ask.owner_id, clip(map(Window.from_json, ask.windows), now()))
    free = [w for w in free if w.end - w.start >= timedelta(minutes=ask.minutes)]
    if not free:
        if ask.channel == "agent":
            await _cancel_task(db, ask)
        return _fail(db, ask, f"to {person.name} lost its time: you are no longer free then")
    ask.windows = [w.to_json() for w in free]
    if ask.channel == "agent":
        await _send(db, ask)
    else:
        await _offer_on_link(ask, person, now())
        if ask.state == "needs_you":
            _notify_proposal(db, ask, person)


async def _book(
    db: AsyncSession, ask: Ask, person: Person, start: datetime, method: str, url: str | None
) -> None:
    ask.state, ask.chosen_start, ask.proposal = "booked", start, None
    db.add(
        Call(
            owner_id=ask.owner_id,
            person_id=person.id,
            ask_id=ask.id,
            starts_at=start,
            minutes=ask.minutes,
            method=method,
            join_url=url,
        )
    )
    user = await db.get_one(User, ask.owner_id)
    notify(
        db, user.id, "call_booked", f"You and {person.name} are set for {when(start, user.timezone)}.", ask.id
    )


async def _cancel_task(db: AsyncSession, ask: Ask) -> None:
    peer = await _peer(db, ask)
    if peer and ask.task_id:
        try:
            await peer.cancel(ask.task_id)
        except (Refused, Unreachable) as e:
            log.info("task not canceled: %s", e)


# What the asker can do


async def approve(db: AsyncSession, ask: Ask, start: datetime) -> None:
    """The asker says yes to a proposed time."""
    if ask.state != "needs_you" or not ask.proposal or start not in times(ask.proposal["starts"]):
        raise AskError("That time is no longer on the table.")
    if start < now() or not await still_free(db, ask.owner_id, start, ask.minutes):
        raise AskError("You are no longer free then. Pick another time.")
    person = await db.get_one(Person, ask.person_id)
    slot = Window(start, start + timedelta(minutes=ask.minutes))
    said_yes = ask.proposal["by_person"]
    ask.windows = [slot.to_json()]
    if said_yes and ask.channel == "agent":
        await _confirm(db, ask, person, start)
        if ask.state == "needs_you":
            await db.commit()
            raise AskError(f"{person.name}'s agent cannot be reached right now. Try again shortly.", 503)
    elif said_yes:
        method, url, _ = await _set_up(db, ask, person, start)
        await _book(db, ask, person, start, method, url)
    else:
        # Only now does the other person hear about this time.
        ask.expires_at = _expiry([slot], ask.minutes)
        ask.reminded_at = None
        if ask.channel == "agent":
            await _send(db, ask)
        else:
            ask.state, ask.proposal, ask.options = "waiting", None, iso([start])
    await db.commit()


async def cancel(db: AsyncSession, ask: Ask) -> None:
    if ask.state not in OPEN_ASK:
        raise AskError("This ask is already closed.")
    ask.state, ask.proposal = "canceled", None
    if ask.channel == "agent":
        await _cancel_task(db, ask)
    await db.commit()


# What the other person can do on the link page


def _answerable(ask: Ask) -> None:
    if ask.state != "waiting" or ask.expires_at <= now():
        raise AskError("This ask is not open any more.")


async def link_accept(db: AsyncSession, ask: Ask, start: datetime) -> bool:
    """True if booked. False if the time was just taken and there are fresh options."""
    _answerable(ask)
    if start not in times(ask.options):
        raise AskError("That time is not one of the options.")
    person = await db.get_one(Person, ask.person_id)
    free = start > now() and await still_free(db, ask.owner_id, start, ask.minutes)
    if free:
        method, url, _ = await _set_up(db, ask, person, start)
        await _book(db, ask, person, start, method, url)
    else:
        await _reoffer(db, ask, person)
    await db.commit()
    return free


async def link_suggest(db: AsyncSession, ask: Ask, windows: list[Window], words: str) -> None:
    _answerable(ask)
    person = await db.get_one(Person, ask.person_id)
    free = await without_busy(db, ask.owner_id, clip(windows, now()))
    _propose(ask, pick(free, ask.minutes, person.timezone), by_person=True, words=words)
    _notify_proposal(db, ask, person)
    await db.commit()


async def link_decline(db: AsyncSession, ask: Ask) -> None:
    _answerable(ask)
    person = await db.get_one(Person, ask.person_id)
    ask.state = "declined"
    notify(
        db, ask.owner_id, "ask_declined", f"The call with {person.name} didn't work out this time.", ask.id
    )
    await db.commit()
