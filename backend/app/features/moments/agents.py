"""The two agents, looking together for a time that suits both people.

Each round looks in both calendars again, and never brings back a time that was turned down. It
ends when a time is agreed, someone stops it, or the days the asker gave run out. Plain code: no
AI ever picks a time. An agent only agrees by itself for someone who has allowed that.
"""

import logging
from dataclasses import replace
from datetime import datetime, timedelta
from uuid import UUID

from app.agent.times import NOTICE, When, span_of, times_to_offer, windows_for
from app.features.chat.inbox import tell
from app.features.chat.models import MomentCard
from app.voice.context import VoiceContext
from app.voice.errors import Refused

from . import service as moments
from .models import Moment, Window, expiry_of, now, overlap, without

log = logging.getLogger("agara.agents")

# Someone who can't do 7 pm rarely can at 7:30, so times close to a "no" are tried last.
AROUND_A_NO = timedelta(hours=1)
# How long a request with no times left waits for the asker to say where else to look.
WAITS = timedelta(days=7)
WEEKS_AHEAD = 4


async def first_look(ctx: VoiceContext, moment: Moment) -> None:
    """The other person's agent compares the times with their calendar, before they need to."""
    asked = [moment.slot(start) for start in moment.options]
    free = await moments.free_for(ctx, moment.other_id, asked)
    left = [slot.start for slot in asked if any(_holds(piece, slot) for piece in free)]
    if not left:
        await _look(ctx, moment)
    elif left != moment.options:
        await _propose(ctx, replace(moment, options=left), is_news=False)
    else:
        await _agree_alone(ctx, moment)


async def none_suit(ctx: VoiceContext, moment: Moment) -> Moment:
    """They turned down every time on offer, so both agents look for others."""
    if moment.state != "asking" or not moment.is_open:
        return moment
    return await _look(ctx, replace(moment, refused=[*moment.refused, *moment.options]))


async def look_later(ctx: VoiceContext, moment: Moment) -> Moment:
    """The asker lets them look past the days they first gave, a week at a time."""
    if moment.state != "suggesting" or not moment.is_open:
        return moment
    zone = (await ctx.directory.profile(moment.asker_id)).time_zone
    for _ in range(WEEKS_AHEAD):
        after = max([now(), *(window.end for window in moment.windows)]).astimezone(zone)
        moment = replace(moment, windows=windows_for(When(), moment.minutes, after))
        if options := await _times_for_both(ctx, moment):
            return await _propose(ctx, replace(moment, options=options))
    return await _propose(ctx, replace(moment, options=[]))


async def allow(ctx: VoiceContext, moment: Moment) -> None:
    """From now on their agent may agree with this asker by itself, starting with this request."""
    await ctx.allowed.add(moment.other_id, moment.asker_id)
    await _agree_alone(ctx, moment)


async def ask_me_again(ctx: VoiceContext, moment: Moment) -> None:
    await ctx.allowed.remove(moment.other_id, moment.asker_id)


async def other_times(
    ctx: VoiceContext, user_id: UUID, moment: Moment, wanted: When, busy: When
) -> Moment:
    """The moment as it would be if this person moved it. Nothing changes yet.

    `wanted` is when they would like it instead, and `busy` is when they can't.
    """
    here = now().astimezone((await ctx.directory.profile(user_id)).time_zone)
    is_asker = user_id == moment.asker_id
    refused = moment.refused
    if moment.chosen_start:
        refused = [*refused, moment.chosen_start]
    elif wanted == When():
        refused = [*refused, *moment.options]
    taken = [span_of(busy, here)] if busy != When() else []
    named = windows_for(wanted, moment.minutes, here) if wanted != When() else moment.windows
    windows = named if is_asker else moment.windows
    draft = replace(moment, refused=refused, windows=without(windows, taken))
    # Only the one who asked can go outside the days they gave.
    options = await _times_for_both(ctx, replace(draft, windows=overlap(draft.windows, named)))
    if not options and is_asker and wanted == When():
        week = without(windows_for(When(), moment.minutes, here), taken)
        draft = replace(draft, windows=week)
        options = await _times_for_both(ctx, draft)
    return replace(draft, options=options)


async def move(ctx: VoiceContext, moment: Moment, draft: Moment) -> Moment:
    """Offer the times in `draft` instead. An agreed time is given up, and leaves the calendars."""
    return await _propose(ctx, draft, gives_up=moment if moment.chosen_start else None)


async def _look(ctx: VoiceContext, moment: Moment) -> Moment:
    return await _propose(ctx, replace(moment, options=await _times_for_both(ctx, moment)))


async def _times_for_both(ctx: VoiceContext, moment: Moment) -> list[datetime]:
    soonest = now() + NOTICE
    free = [Window(max(w.start, soonest), w.end) for w in moment.windows if w.end > soonest]
    zones = []
    for user_id in _users(moment):
        free = await moments.free_for(ctx, user_id, free)
        zones.append((await ctx.directory.profile(user_id)).time_zone)
    if moment.other_id is None:
        # Someone with no app has no calendar here, but still sleeps at night.
        person = await ctx.directory.person(moment.asker_id, moment.person_id)
        zones += [person.time_zone] if person else []
    for margin in (AROUND_A_NO, timedelta()):
        refused = [
            Window(slot.start - margin, slot.end + margin)
            for slot in map(moment.slot, moment.refused)
        ]
        if options := times_to_offer(without(free, refused), moment.minutes, zones):
            return options
    return []


async def _propose(
    ctx: VoiceContext, moment: Moment, is_news: bool = True, gives_up: Moment | None = None
) -> Moment:
    """Put the new times to the other person, or say that there are none left."""
    options = moment.options
    saved = await ctx.moments.next_round(
        replace(
            moment,
            state="asking" if options else "suggesting",
            expires_at=expiry_of(options) if options else now() + WAITS,
        ),
        gives_up=gives_up and gives_up.chosen_start,
    )
    if saved is None:
        # Another tap settled it or moved it on a moment ago.
        return await ctx.moments.get(moment.id) or moment
    if gives_up:
        await moments.unbook(ctx, gives_up)
    if agreed := await _agree_alone(ctx, saved):
        return agreed
    if is_news:
        for user_id in _users(saved):
            card = MomentCard(moment_id=saved.id)
            await tell(ctx, user_id, card, saved.id, f"round {saved.round}")
    return saved


async def _agree_alone(ctx: VoiceContext, moment: Moment) -> Moment | None:
    """Their agent takes the first time that still suits both, if they have allowed it to."""
    if moment.other_id is None or not await ctx.allowed.has(moment.other_id, moment.asker_id):
        return None
    for start in await moments.options_now(ctx, moment):
        try:
            # With a calendar that can't be read, only the person themselves can say yes.
            for user_id in (moment.asker_id, moment.other_id):
                await ctx.calendars.free(user_id, [moment.slot(start)])
            return await moments.answer(ctx, moment, start)
        except Refused:
            continue
        except Exception as error:  # noqa: BLE001
            log.error("agent could not agree: %s", type(error).__name__)
            return None
    return None


def _users(moment: Moment) -> list[UUID]:
    return [user_id for user_id in (moment.asker_id, moment.other_id) if user_id]


def _holds(window: Window, slot: Window) -> bool:
    return window.start <= slot.start and slot.end <= window.end
