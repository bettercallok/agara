"""The chat: the person says something, their agent answers with a card, and a yes sends it."""

import asyncio
import logging
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from uuid import UUID, uuid5

from app.agent.errands import understand_all
from app.agent.follow_up import FollowUp, follow_up
from app.agent.replies import is_no, is_yes
from app.agent.times import span_of, time_to_remind, times_to_offer, windows_for
from app.agent.understand import Request
from app.features.moments import agents
from app.features.moments import service as moments
from app.features.moments.models import Moment, expiry_of, now
from app.features.reminders.store import Reminder
from app.features.thoughts import service as thoughts
from app.features.thoughts.models import Thought
from app.voice.context import Person, VoiceContext
from app.voice.errors import NotFound, Refused
from app.voice.files import mime_of
from app.voice.media import voice_extension
from app.voice.sarvam import DAILY_LIMIT, SpeechError

from .inbox import tell
from .models import (
    CalendarCard,
    CallCard,
    CancelCard,
    Card,
    ChatMessage,
    HelpCard,
    MomentCard,
    MoveCard,
    NoTimesCard,
    PlanCard,
    ReminderCard,
    RemindersCard,
    ThoughtCard,
    WhoCard,
    WhyWho,
)
from .recall import Recall, recall

log = logging.getLogger("agara.chat")

# Long enough to catch up, and short enough to say yes to.
USUAL_MINUTES = 20
# Sent with the times when they type "yes" and have not written a line of their own.
USUAL_LINE = {
    "hi-IN": "हम कब बात कर सकते हैं? जो समय ठीक लगे, चुन लीजिए।",
    "en-IN": "When can we talk? Pick a time that suits you.",
}


@dataclass(frozen=True)
class NewMessage:
    client_id: UUID
    words: str | None = None
    voice: bytes | None = None
    duration_ms: int | None = None


async def say(
    ctx: VoiceContext, owner_id: UUID, new: NewMessage
) -> tuple[ChatMessage, ChatMessage, Thought | None]:
    """Keep what the person said, and answer it.

    Safe to send again: both messages have IDs worked out from the phone's own, so a resend
    finds them, and one that was cut off halfway is finished.
    """
    message_id = uuid5(owner_id, str(new.client_id))
    mine = await ctx.chat.get(owner_id, message_id)
    earlier = await _open_request(ctx, owner_id, before=mine)
    if mine is None:
        mine = await _keep(ctx, owner_id, message_id, new)

    answer = await ctx.chat.get(owner_id, _answer_id(mine))
    thought = None
    if answer is None:
        before = await recall(ctx, owner_id, before=mine)
        if card_and_thought := await _reply(ctx, mine, before.proposed):
            card, thought = card_and_thought
        else:
            mine, card = await _answer(ctx, mine, earlier, before)
        answer = ChatMessage(id=_answer_id(mine), owner_id=owner_id, author="agent", card=card)
        if not await ctx.chat.add(answer):
            answer = await get(ctx, owner_id, answer.id)
    return mine, answer, thought


async def _reply(
    ctx: VoiceContext, mine: ChatMessage, proposed: ChatMessage | None
) -> tuple[Card, Thought | None] | None:
    """A typed yes or no to what the agent just proposed. It does the same as the button."""
    if proposed is None or not mine.words:
        return None
    if is_no(mine.words):
        return HelpCard(why="left_alone"), None
    if not is_yes(mine.words):
        return None
    words = None
    if isinstance(proposed.card, PlanCard):
        request = proposed.card.request
        if request.voice_id is None:
            language = (await ctx.directory.profile(mine.owner_id)).language
            usual = USUAL_LINE.get(language, USUAL_LINE["en-IN"]) if proposed.card.options else None
            words = request.words_to_send or usual
            if words is None:
                return proposed.card, None
    try:
        done, thought = await say_yes(ctx, mine.owner_id, proposed.id, words)
    except Refused:
        return HelpCard(why="time_passed"), None
    return done.card, thought


def _answer_id(message: ChatMessage) -> UUID:
    return uuid5(message.id, "answer")


async def get(ctx: VoiceContext, owner_id: UUID, message_id: UUID) -> ChatMessage:
    message = await ctx.chat.get(owner_id, message_id)
    if message is None:
        raise NotFound("We can't find that message.")
    return message


async def _keep(
    ctx: VoiceContext, owner_id: UUID, message_id: UUID, new: NewMessage
) -> ChatMessage:
    message = ChatMessage(id=message_id, owner_id=owner_id, author="me")
    if new.voice:
        length = thoughts.checked_length(new.duration_ms)
        path = f"{owner_id}/chat/{message_id}{voice_extension(new.voice)}"
        await ctx.files.put(path, new.voice)
        message = replace(message, voice_path=path, duration_ms=length)
    else:
        words = thoughts.tidy_words(new.words)
        if not words:
            raise Refused("Say or write something first.")
        message = replace(message, words=words)
    await ctx.chat.add(message)
    return message


async def _open_request(
    ctx: VoiceContext, owner_id: UUID, before: ChatMessage | None
) -> Request | None:
    """What the person last asked for, if nothing was sent yet. "No, Sunday" then makes sense."""
    said = [m for m in await ctx.chat.latest(owner_id) if m.author == "me"]
    if before:
        said = [m for m in said if m.created_at < before.created_at]
    answer = await ctx.chat.get(owner_id, _answer_id(said[-1])) if said else None
    is_open = answer and isinstance(answer.card, WhoCard | PlanCard | NoTimesCard | ReminderCard)
    return answer.card.request if is_open else None


async def _answer(
    ctx: VoiceContext, mine: ChatMessage, earlier: Request | None, before: Recall
) -> tuple[ChatMessage, Card]:
    people = await ctx.directory.people(mine.owner_id)
    voice_id = mine.id if mine.voice_path else None
    try:
        if mine.words is None:
            mine = await _listen(ctx, mine, people)
        if ctx.reader is None:
            raise SpeechError("no_key")
        profile = await ctx.directory.profile(mine.owner_id)
        here = now().astimezone(profile.time_zone)
        request, about = await asyncio.gather(
            understand_all(
                ctx.reader, mine.words, people, here, earlier, voice_id, before.last_person
            ),
            _about_a_call(ctx, mine.words, here, before, people, must_name=earlier is not None),
        )
    except SpeechError as error:
        if not people:
            return mine, HelpCard(why=_why(error))
        # The app still works without the AI: they tap a name, and we offer the usual times.
        return mine, WhoCard(why=_why(error), request=Request(voice_id=voice_id))
    match request.intent:
        case "remind":
            return mine, await _remind(ctx, mine, request, here)
        case "see_reminders":
            return mine, RemindersCard()
    # "What do I have on Sunday?" is about the whole day, and not only the call in it.
    asks_for_day = request.intent == "see_calendar" and about and about.what == "show"
    if about and (about.is_named or not asks_for_day):
        return mine, await _change_call(ctx, mine.owner_id, about)
    match request.intent:
        case "see_calendar":
            return mine, await _look_in_calendar(ctx, mine.owner_id, request, here)
        case "something_else":
            return mine, HelpCard(why="not_understood")
    if not people:
        return mine, HelpCard(why="nobody_yet")
    return mine, await _card_for(ctx, mine.owner_id, request)


async def _about_a_call(
    ctx: VoiceContext,
    said: str,
    here: datetime,
    before: Recall,
    people: list[Person],
    must_name: bool,
) -> FollowUp | None:
    if not before.calls:
        return None
    try:
        names = [person.nickname for person in people]
        return await follow_up(
            ctx.reader, said, here, before.calls, names, before.conversation, must_name
        )
    except SpeechError:
        # The other reading of the same words may still make sense.
        return None


async def _change_call(ctx: VoiceContext, me: UUID, about: FollowUp) -> Card:
    moment = about.moment_id and await ctx.moments.get(about.moment_id)
    if not moment:
        return HelpCard(why="no_call")
    if about.what == "show":
        return MomentCard(moment_id=moment.id)
    if about.what == "cancel":
        return CancelCard(moment_id=moment.id)
    draft = await agents.other_times(ctx, me, moment, about.wanted, about.busy)
    if me == moment.other_id and moment.state == "asking":
        # They were asked and can't make it, so there is nothing to give up. New times come at once.
        await agents.move(ctx, moment, draft)
        return MomentCard(moment_id=moment.id)
    return MoveCard(
        moment_id=moment.id,
        round=moment.round,
        start=moment.chosen_start,
        options=draft.options,
        windows=draft.windows,
        refused=draft.refused,
    )


async def _remind(ctx: VoiceContext, mine: ChatMessage, request: Request, here: datetime) -> Card:
    if request.in_minutes:
        at = here + timedelta(minutes=request.in_minutes)
    else:
        at = time_to_remind(request.when, here)
    if at and at <= here:
        return HelpCard(why="time_passed")
    # The ID comes from the message, so a resend does not add it twice.
    reminder_id = request.reminder_id or uuid5(mine.id, "reminder")
    await ctx.reminders.save(
        Reminder(id=reminder_id, owner_id=mine.owner_id, what=request.remind_of, at=at)
    )
    still_open = request.model_copy(update={"reminder_id": reminder_id})
    return ReminderCard(reminder_id=reminder_id, request=None if at else still_open)


async def _look_in_calendar(
    ctx: VoiceContext, owner_id: UUID, request: Request, here: datetime
) -> Card:
    span = span_of(request.when, here)
    try:
        events = await ctx.calendars.events(owner_id, span)
    except Exception as error:  # noqa: BLE001
        log.error("calendar read failed: %s", type(error).__name__)
        return CalendarCard(state="unavailable", start=span.start, end=span.end)
    state = "not_connected" if events is None else "found"
    return CalendarCard(state=state, start=span.start, end=span.end, events=events or [])


async def _listen(ctx: VoiceContext, mine: ChatMessage, people: list[Person]) -> ChatMessage:
    if ctx.speech is None:
        raise SpeechError("no_key")
    audio = await ctx.files.get(mine.voice_path)
    names = [person.nickname for person in people]
    heard = await ctx.speech.transcribe(audio, mime_of(mine.voice_path), names)
    await ctx.chat.set_words(mine.owner_id, mine.id, heard.text)
    return replace(mine, words=heard.text)


def _why(error: SpeechError) -> WhyWho:
    return {DAILY_LIMIT: "daily_limit", "nothing_heard": "not_heard"}.get(error.reason, "no_answer")


async def _card_for(ctx: VoiceContext, owner_id: UUID, request: Request) -> Card:
    person = request.person_id and await ctx.directory.person(owner_id, request.person_id)
    if not person:
        why = "not_in_circle" if request.name_said else "nobody_named"
        return WhoCard(why=why, request=request)
    if request.intent == "start_now":
        return CallCard(person_id=person.id)
    can_be_sent_to = person.user_id is not None or person.has_whatsapp
    if request.intent == "send_thought":
        return PlanCard(request=request) if can_be_sent_to else CallCard(person_id=person.id)

    options = await _times(ctx, owner_id, person, request)
    if not can_be_sent_to:
        return CallCard(person_id=person.id, best_time=options[0] if options else None)
    if not options:
        return NoTimesCard(request=request)
    # Someone with no app picks up a phone more easily than a video call.
    is_call = request.by == "phone" or (request.by is None and person.user_id is None)
    return PlanCard(request=request, options=options, way="phone" if is_call else "meet")


async def _times(
    ctx: VoiceContext, owner_id: UUID, person: Person, request: Request
) -> list[datetime]:
    """Times that suit the asker. The other person, or their agent, then chooses."""
    profile = await ctx.directory.profile(owner_id)
    zone = profile.time_zone
    minutes = request.minutes or USUAL_MINUTES
    wished = windows_for(request.when, minutes, now().astimezone(zone))
    # A clock time they named themselves matters more than their usual quiet hours.
    free = await moments.free_for(ctx, owner_id, wished, keeps_quiet=not request.when.at)
    return times_to_offer(free, minutes, [zone, person.time_zone])


async def choose_person(
    ctx: VoiceContext, owner_id: UUID, message_id: UUID, person_id: UUID
) -> ChatMessage:
    """They tapped a name under "Who do you mean?". The rest of the request stands."""
    message = await get(ctx, owner_id, message_id)
    if not isinstance(message.card, WhoCard):
        return message
    if await ctx.directory.person(owner_id, person_id) is None:
        raise NotFound("That person isn't in your circle.")
    request = message.card.request.model_copy(update={"person_id": person_id})
    card = await _card_for(ctx, owner_id, request)
    await ctx.chat.set_card(owner_id, message_id, card)
    return replace(message, card=card)


async def say_yes(
    ctx: VoiceContext, owner_id: UUID, message_id: UUID, words: str | None
) -> tuple[ChatMessage, Thought | None]:
    """The person agreed to the plan, so it goes out now, and only now.

    Without `words`, their voice note goes. Returns a new thought that still needs its words.
    """
    message = await get(ctx, owner_id, message_id)
    card = message.card
    if isinstance(card, MomentCard | ThoughtCard):
        return message, None  # a second tap
    if isinstance(card, MoveCard | CancelCard):
        done = await _do_change(ctx, owner_id, card)
        await ctx.chat.set_card(owner_id, message_id, done)
        return replace(message, card=done), None
    if not isinstance(card, PlanCard):
        raise Refused("There is nothing to send yet.")
    person = await ctx.directory.person(owner_id, card.request.person_id)
    if person is None:
        raise NotFound("That person isn't in your circle.")
    options = [start for start in card.options if start > now()]
    if card.options and not options:
        raise Refused("Those times have passed. Please ask for new ones.")

    thought, is_new = await _make_thought(ctx, owner_id, message_id, card.request, words)
    done: Card
    if options:
        moment = await _make_moment(ctx, owner_id, message_id, card, person, options, thought)
        done = MomentCard(moment_id=moment.id)
    else:
        done = ThoughtCard(thought_id=thought.id, owner_id=owner_id)
        if person.user_id:
            await tell(ctx, person.user_id, done, thought.id, "sent")
    if person.user_id:
        # By WhatsApp, it counts as sent once its link is made.
        await thoughts.mark_sent(ctx, thought)
    await ctx.chat.set_card(owner_id, message_id, done)
    return replace(message, card=done), thought if is_new else None


async def _do_change(ctx: VoiceContext, me: UUID, card: MoveCard | CancelCard) -> MomentCard:
    moment = await moments.get(ctx, me, card.moment_id)
    if isinstance(card, CancelCard):
        await moments.withdraw(ctx, moment)
    elif (moment.round, moment.chosen_start) == (card.round, card.start):
        options = [start for start in card.options if start > now()]
        if not options:
            raise Refused("Those times have passed. Please ask for new ones.")
        draft = replace(moment, options=options, windows=card.windows, refused=card.refused)
        await agents.move(ctx, moment, draft)
    # Otherwise it was settled or moved since, and they see how it stands now.
    return MomentCard(moment_id=moment.id)


async def _make_thought(
    ctx: VoiceContext, owner_id: UUID, message_id: UUID, request: Request, words: str | None
) -> tuple[Thought, bool]:
    new = thoughts.NewThought(
        person_id=request.person_id, kind="text", client_id=message_id, words=words
    )
    if words is None:
        note = request.voice_id and await ctx.chat.get(owner_id, request.voice_id)
        if not note:
            raise Refused("Write a line first.")
        new = replace(
            new,
            kind="voice",
            words=note.words,
            file=await ctx.files.get(note.voice_path),
            duration_ms=note.duration_ms,
        )
    return await thoughts.create(ctx, owner_id, new)


async def _make_moment(
    ctx: VoiceContext,
    owner_id: UUID,
    message_id: UUID,
    card: PlanCard,
    person: Person,
    options: list[datetime],
    thought: Thought,
) -> Moment:
    minutes = card.request.minutes or USUAL_MINUTES
    zone = (await ctx.directory.profile(owner_id)).time_zone
    moment = Moment(
        id=uuid5(message_id, "moment"),
        asker_id=owner_id,
        person_id=person.id,
        other_id=person.user_id,
        minutes=minutes,
        way=card.way,
        # All the time they said would do, so that the other person's agent can suggest more.
        windows=windows_for(card.request.when, minutes, now().astimezone(zone)),
        options=options,
        expires_at=expiry_of(options),
        thought_id=thought.id,
    )
    await moments.ask(ctx, moment)
    return moment
