"""The rules for a request to talk. Dadi's page, both chats and both agents all come here."""

import logging
import re
from datetime import datetime, timedelta
from uuid import UUID

from app.agent.times import quiet_windows
from app.features.chat.inbox import tell
from app.features.chat.models import MomentCard
from app.voice.context import VoiceContext
from app.voice.errors import NotFound, Refused

from .models import Moment, Window, without

log = logging.getLogger("agara.moments")

_MEET_LINK = re.compile(r"https://meet\.google\.com/[a-z]{3,4}-[a-z]{4}-[a-z]{3,4}")


async def ask(ctx: VoiceContext, moment: Moment) -> None:
    """Put the question to the other person. Someone with no app gets it by link instead."""
    is_new = await ctx.moments.add(moment)
    if moment.other_id is None:
        return
    await tell(ctx, moment.other_id, MomentCard(moment_id=moment.id), moment.id, "asked")
    if is_new:
        for hook in ctx.on_ask:
            try:
                await hook(moment)
            except Exception as error:  # noqa: BLE001
                # They still have the times in their chat, and can tap one themselves.
                log.error("ask hook failed: %s", type(error).__name__)


async def get(ctx: VoiceContext, user_id: UUID, moment_id: UUID) -> Moment:
    """A moment, only for one of its two people."""
    moment = await ctx.moments.get(moment_id)
    if moment is None or user_id not in (moment.asker_id, moment.other_id):
        raise NotFound("We can't find that request.")
    return moment


async def taken(ctx: VoiceContext, user_id: UUID) -> list[Window]:
    """The calls this person has already agreed to, whether or not a calendar is connected."""
    return [
        Window(m.chosen_start, m.chosen_start + timedelta(minutes=m.minutes))
        for m in await ctx.moments.agreed(user_id)
    ]


async def free_for(
    ctx: VoiceContext, user_id: UUID, windows: list[Window], keeps_quiet: bool = True
) -> list[Window]:
    """The parts of these windows that suit one person: their calendar, their calls and, unless
    they asked for that exact time, their quiet hours."""
    try:
        free = await ctx.calendars.free(user_id, windows)
    except Exception as error:  # noqa: BLE001
        # A person sees the times before anything is settled, and it is checked again then.
        log.error("calendar check failed: %s", type(error).__name__)
        free = windows
    free = without(free, await taken(ctx, user_id))
    profile = await ctx.directory.profile(user_id)
    if profile.quiet_hours and keeps_quiet:
        free = without(free, quiet_windows(free, profile.quiet_hours, profile.time_zone))
    return free


async def options_now(ctx: VoiceContext, moment: Moment) -> list[datetime]:
    """The times that can still be chosen: not passed, and not taken by another call since."""
    if not moment.is_open:
        return []
    busy = await taken(ctx, moment.asker_id)
    if moment.other_id:
        busy += await taken(ctx, moment.other_id)
    slots = map(moment.slot, moment.options_left)
    return [slot.start for slot in slots if without([slot], busy) == [slot]]


async def answer(ctx: VoiceContext, moment: Moment, start: datetime | None) -> Moment:
    """The other person chose a time, or None because none of them suits.

    The first answer counts. A second one, from another tap or another phone, changes nothing
    and shows what was settled.
    """
    if not moment.is_open:
        return moment
    if start is None:
        settled = await ctx.moments.close(moment.id)
    elif start in await options_now(ctx, moment) and await _is_still_free(ctx, moment, start):
        settled = await ctx.moments.agree(moment.id, start)
    else:
        raise Refused("That time is no longer free. Please pick another one.")
    if settled is None:
        return await ctx.moments.get(moment.id) or moment
    if settled.state == "agreed":
        settled = await _book(ctx, settled)
    for user_id in {settled.asker_id, settled.other_id} - {None}:
        # A call that was moved is agreed a second time, and they hear of that too.
        event = f"{settled.state} {settled.round}"
        await tell(ctx, user_id, MomentCard(moment_id=settled.id), settled.id, event)
    return settled


async def withdraw(ctx: VoiceContext, moment: Moment) -> Moment:
    """Either of the two calls it off, whether or not a time was agreed."""
    stopped = await ctx.moments.withdraw(moment.id)
    if stopped is None:
        return await ctx.moments.get(moment.id) or moment
    if moment.state == "agreed":
        await unbook(ctx, moment)
    for user_id in {stopped.asker_id, stopped.other_id} - {None}:
        await tell(ctx, user_id, MomentCard(moment_id=stopped.id), stopped.id, "withdrawn")
    return stopped


async def unbook(ctx: VoiceContext, moment: Moment) -> None:
    """Take an agreed call out of the calendars. `moment` is as it was while it was agreed."""
    try:
        await ctx.calendars.cancel(moment)
    except Exception as error:  # noqa: BLE001
        log.error("unbooking failed: %s", type(error).__name__)


async def _is_still_free(ctx: VoiceContext, moment: Moment, start: datetime) -> bool:
    """Look at both calendars once more, as hours may have passed since the times were offered."""
    call = [moment.slot(start)]
    for user_id in {moment.asker_id, moment.other_id} - {None}:
        try:
            if await ctx.calendars.free(user_id, call) != call:
                return False
        except Exception as error:  # noqa: BLE001
            # They have both said yes to this time, so a calendar that is down is no reason to stop.
            log.error("calendar check failed: %s", type(error).__name__)
    return True


async def _book(ctx: VoiceContext, moment: Moment) -> Moment:
    """Add it to the calendars. The two have agreed, whether or not that works."""
    try:
        url = await ctx.calendars.book(moment)
    except Exception as error:  # noqa: BLE001
        log.error("booking failed: %s", type(error).__name__)
        return moment
    return (url and await ctx.moments.set_join_url(moment.id, url)) or moment


async def add_meet_link(ctx: VoiceContext, moment: Moment, url: str) -> Moment:
    """For someone with no calendar connected, who made the link themselves."""
    # The other person will tap this, so it can only ever lead to Google Meet.
    found = _MEET_LINK.search(url.strip())
    if not found:
        raise Refused("Paste a link that starts with https://meet.google.com/")
    changed = await ctx.moments.set_join_url(moment.id, found[0])
    if changed is None:
        raise Refused("Agree on a time first.")
    return changed
