"""What the chat was about just now, so that "her", "yes" and "I'm busy then" make sense."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from app.agent.follow_up import Call
from app.features.moments.models import Moment, now
from app.voice.context import Person, VoiceContext

from .models import (
    CalendarCard,
    CallCard,
    CancelCard,
    Card,
    ChatMessage,
    MomentCard,
    MoveCard,
    NoTimesCard,
    PlanCard,
    ReminderCard,
    ThoughtCard,
    WhoCard,
)

MESSAGES_TOLD = 6
LONGEST_TOLD = 200


@dataclass(frozen=True)
class Recall:
    # The last few messages, oldest first, in a line each.
    conversation: list[str]
    # Calls that are agreed or asked for and still ahead, the one talked about last first.
    calls: list[Call]
    last_person: Person | None
    # What the agent offered to do in its last message, if it still waits for a yes.
    proposed: ChatMessage | None


async def recall(ctx: VoiceContext, me: UUID, before: ChatMessage | None = None) -> Recall:
    messages = await ctx.chat.latest(me)
    if before:
        messages = [m for m in messages if m.created_at < before.created_at]
    zone = (await ctx.directory.profile(me)).time_zone

    found: dict[UUID, Moment] = {}
    last_person = None
    for message in reversed(messages):
        moment = await _moment_of(ctx, me, message.card)
        if moment:
            found.setdefault(moment.id, moment)
        last_person = last_person or await _person_of(ctx, me, message.card, moment)
    for moment in await ctx.moments.agreed(me):
        found.setdefault(moment.id, moment)

    calls = []
    for moment in found.values():
        person = await person_in(ctx, me, moment)
        if person and is_ahead(moment):
            calls.append(Call(moment.id, person.nickname, _status(moment, me, zone)))

    lines = []
    for message in messages[-MESSAGES_TOLD:]:
        if message.author == "me":
            lines.append(f"Person: {(message.words or 'a voice note')[:LONGEST_TOLD]}")
        else:
            lines.append(f"You: {await _told(ctx, me, message.card, zone)}")
    last = messages[-1] if messages else None
    return Recall(lines, calls, last_person, last if last and _waits(last.card) else None)


def is_ahead(moment: Moment) -> bool:
    if moment.state == "agreed":
        return moment.chosen_start + timedelta(minutes=moment.minutes) > now()
    return moment.is_open


async def person_in(ctx: VoiceContext, me: UUID, moment: Moment) -> Person | None:
    """The other person, in this person's own circle."""
    if moment.asker_id == me:
        return await ctx.directory.person(me, moment.person_id)
    people = await ctx.directory.people(me)
    return next((p for p in people if p.user_id == moment.asker_id), None)


def _waits(card: Card | None) -> bool:
    return isinstance(card, PlanCard | CancelCard) or (
        isinstance(card, MoveCard) and bool(card.options)
    )


async def _moment_of(ctx: VoiceContext, me: UUID, card: Card | None) -> Moment | None:
    if not isinstance(card, MomentCard | MoveCard | CancelCard):
        return None
    moment = await ctx.moments.get(card.moment_id)
    return moment if moment and me in (moment.asker_id, moment.other_id) else None


async def _person_of(
    ctx: VoiceContext, me: UUID, card: Card | None, moment: Moment | None
) -> Person | None:
    match card:
        case MomentCard() | MoveCard() | CancelCard():
            return moment and await person_in(ctx, me, moment)
        case PlanCard() | NoTimesCard() | WhoCard():
            person_id = card.request.person_id
        case CallCard():
            person_id = card.person_id
        case ThoughtCard():
            thought = await ctx.thoughts.get(card.owner_id, card.thought_id)
            if thought and thought.owner_id != me:
                people = await ctx.directory.people(me)
                return next((p for p in people if p.user_id == thought.owner_id), None)
            person_id = thought and thought.person_id
        case _:
            return None
    return person_id and await ctx.directory.person(me, person_id)


async def _told(ctx: VoiceContext, me: UUID, card: Card | None, zone) -> str:
    moment = await _moment_of(ctx, me, card)
    person = await _person_of(ctx, me, card, moment)
    name = person.nickname if person else "someone"
    match card:
        case PlanCard():
            times = f" at one of these times: {_times(card.options, zone)}" if card.options else ""
            return f"Shall I ask {name}{times}? Not sent yet."
        case MoveCard():
            if not card.options:
                return f"I found no other time with {name} then."
            return f"Shall I move the call with {name} to one of {_times(card.options, zone)}?"
        case CancelCard():
            return f"Shall I cancel the call with {name}?"
        case MomentCard():
            return f"{name}: {_status(moment, me, zone)}" if moment else "That call is gone."
        case NoTimesCard():
            return f"I found no time with {name} then."
        case CallCard():
            return f"You could phone {name}."
        case WhoCard():
            return "Who do you mean?"
        case ThoughtCard():
            return f"A message between you and {name}."
        case ReminderCard():
            return "I keep a reminder for you."
        case CalendarCard():
            return "This is in your calendar."
    return "I did not understand that."


def _status(moment: Moment, me: UUID, zone) -> str:
    if moment.state == "agreed":
        return f"agreed for {_time(moment.chosen_start, zone)}"
    if moment.state in ("closed", "withdrawn"):
        return "called off"
    if moment.state == "suggesting":
        return "asked, and no time suits both yet"
    who = "the person asked them" if moment.asker_id == me else "they asked the person"
    return f"{who}, no answer yet, on offer: {_times(moment.options, zone)}"


def _times(times: list[datetime], zone) -> str:
    return "; ".join(_time(start, zone) for start in times)


def _time(start: datetime, zone) -> str:
    return f"{start.astimezone(zone):%A %-d %B at %H:%M}"
