"""What a person sees in their chat. Each card shows how things stand now."""

from uuid import UUID

from app.features.moments import service as moments
from app.features.moments.models import Moment
from app.features.reminders.store import Reminder
from app.features.thoughts import service as thoughts
from app.voice.context import VoiceContext
from app.voice.phone import international

from .models import (
    CalendarCard,
    CallCard,
    CallOut,
    CancelCard,
    CancelOut,
    Card,
    CardOut,
    ChatMessage,
    Choice,
    HelpCard,
    HelpOut,
    MessageOut,
    MomentCard,
    MomentOut,
    MoveCard,
    MoveOut,
    NoTimesCard,
    NoTimesOut,
    PlanCard,
    PlanOut,
    ReminderCard,
    ReminderLine,
    ReminderOut,
    RemindersCard,
    RemindersOut,
    ThoughtCard,
    ThoughtCardOut,
    WhoCard,
    WhoOut,
)
from .service import USUAL_MINUTES


async def show(ctx: VoiceContext, message: ChatMessage) -> MessageOut:
    return MessageOut(
        id=message.id,
        author=message.author,
        words=message.words,
        voice_url=await _link(ctx, message.voice_path),
        duration_ms=message.duration_ms,
        card=await _card(ctx, message.owner_id, message.card) if message.card else None,
        created_at=message.created_at,
    )


async def _link(ctx: VoiceContext, path: str | None) -> str | None:
    return await ctx.files.link(path) if path else None


async def _card(ctx: VoiceContext, me: UUID, card: Card) -> CardOut | None:
    """None when what it was about is gone, such as someone who left the circle."""
    match card:
        case WhoCard():
            people = await ctx.directory.people(me)
            return WhoOut(
                why=card.why,
                name_said=card.request.name_said,
                people=[Choice(person_id=p.id, nickname=p.nickname) for p in people],
            )
        case PlanCard():
            return await _plan(ctx, me, card)
        case NoTimesCard():
            person = await ctx.directory.person(me, card.request.person_id)
            return person and NoTimesOut(nickname=person.nickname)
        case CallCard():
            person = await ctx.directory.person(me, card.person_id)
            return person and CallOut(
                nickname=person.nickname,
                phone=international(person.phone) or international(person.whatsapp_phone),
                best_time=card.best_time,
            )
        case MomentCard():
            moment = await ctx.moments.get(card.moment_id)
            return moment and await _moment(ctx, me, moment)
        case MoveCard() | CancelCard():
            return await _change(ctx, me, card)
        case ThoughtCard():
            return await _thought(ctx, me, card)
        case HelpCard():
            return HelpOut(why=card.why)
        case ReminderCard():
            found = await ctx.reminders.get(me, card.reminder_id)
            return found and ReminderOut(**_line(found), is_due=card.is_due)
        case RemindersCard():
            found = await ctx.reminders.open(me)
            return RemindersOut(reminders=[ReminderLine(**_line(r)) for r in found])
        case CalendarCard():
            return card


def _line(reminder: Reminder) -> dict:
    return {
        "reminder_id": reminder.id,
        "what": reminder.what,
        "at": reminder.at,
        "state": reminder.state,
    }


async def _plan(ctx: VoiceContext, me: UUID, card: PlanCard) -> PlanOut | None:
    request = card.request
    person = await ctx.directory.person(me, request.person_id)
    if person is None:
        return None
    note = request.voice_id and await ctx.chat.get(me, request.voice_id)
    return PlanOut(
        intent=request.intent,
        nickname=person.nickname,
        language=person.language,
        has_app=person.user_id is not None,
        minutes=(request.minutes or USUAL_MINUTES) if card.options else None,
        options=card.options,
        way=card.way,
        words_to_send=request.words_to_send,
        voice_url=await _link(ctx, note.voice_path) if note else None,
        voice_ms=note.duration_ms if note else None,
        voice_words=note.words if note else None,
    )


async def _moment(ctx: VoiceContext, me: UUID, moment: Moment) -> MomentOut | None:
    is_mine = moment.asker_id == me
    nickname = await _nickname(ctx, me, moment.asker_id, moment.person_id)
    thought = moment.thought_id and await ctx.thoughts.get(moment.asker_id, moment.thought_id)
    if nickname is None:
        return None
    options = await moments.options_now(ctx, moment)
    if moment.state == "agreed":
        state = "agreed"
    elif moment.state == "closed":
        state = "none_suited"
    elif moment.state == "withdrawn":
        state = "cancelled"
    elif moment.state == "suggesting" and moment.is_open:
        state = "out_of_times"
    else:
        state = "asking" if options else "over"
    return MomentOut(
        moment_id=moment.id,
        nickname=nickname,
        is_mine=is_mine,
        has_app=moment.other_id is not None,
        minutes=moment.minutes,
        way=moment.way,
        state=state,
        round=moment.round,
        moved_from=moment.moved_from,
        is_again=bool(moment.refused),
        agent_may_agree=not is_mine and await ctx.allowed.has(me, moment.asker_id),
        options=options,
        chosen_start=moment.chosen_start,
        join_url=moment.join_url,
        thought=await thoughts.show_receiver(ctx, thought) if thought else None,
        thought_id=moment.thought_id if is_mine else None,
    )


async def _change(ctx: VoiceContext, me: UUID, card: MoveCard | CancelCard) -> CardOut | None:
    moment = await ctx.moments.get(card.moment_id)
    nickname = moment and await _nickname(ctx, me, moment.asker_id, moment.person_id)
    if not nickname:
        return None
    if isinstance(card, MoveCard):
        return MoveOut(nickname=nickname, start=card.start, options=card.options)
    return CancelOut(
        nickname=nickname, has_app=moment.other_id is not None, start=moment.chosen_start
    )


async def _thought(ctx: VoiceContext, me: UUID, card: ThoughtCard) -> ThoughtCardOut | None:
    # Only the server writes cards, so an owner named in one is someone who sent this.
    thought = await ctx.thoughts.get(card.owner_id, card.thought_id)
    nickname = thought and await _nickname(ctx, me, thought.owner_id, thought.person_id)
    if not nickname:
        return None
    is_mine = thought.owner_id == me and thought.from_side == "me"
    person = await ctx.directory.person(me, thought.person_id) if is_mine else None
    return ThoughtCardOut(
        nickname=nickname,
        is_mine=is_mine,
        has_app=person is not None and person.user_id is not None,
        thought=await thoughts.show_receiver(ctx, thought),
        thought_id=thought.id if is_mine else None,
    )


async def _nickname(ctx: VoiceContext, me: UUID, owner_id: UUID, person_id: UUID) -> str | None:
    """The other person in something of `owner_id`'s, by the name this person uses for them."""
    if owner_id == me:
        person = await ctx.directory.person(me, person_id)
        return person.nickname if person else None
    for person in await ctx.directory.people(me):
        if person.user_id == owner_id:
            return person.nickname
    return (await ctx.directory.profile(owner_id)).name
