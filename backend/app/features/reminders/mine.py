"""Reminders set by talking to your agent. When one is due, it turns up in the chat.

They go to nobody else, so they are kept without asking first, and can be removed with one tap.
"""

import asyncio
import logging
from uuid import UUID

from app.features.chat.inbox import tell
from app.features.chat.models import ReminderCard
from app.voice.context import VoiceContext
from app.voice.errors import NotFound

from .store import Reminder

log = logging.getLogger("agara.reminders")

CHECK_SECONDS = 15


async def finish(ctx: VoiceContext, owner_id: UUID, reminder_id: UUID) -> None:
    await _settle(ctx, owner_id, reminder_id, "done")


async def remove(ctx: VoiceContext, owner_id: UUID, reminder_id: UUID) -> None:
    await _settle(ctx, owner_id, reminder_id, "cancelled")


async def _settle(ctx: VoiceContext, owner_id: UUID, reminder_id: UUID, state: str) -> None:
    if await ctx.reminders.set_state(owner_id, reminder_id, state):
        return
    # A second tap changes nothing.
    if await ctx.reminders.get(owner_id, reminder_id) is None:
        raise NotFound("We can't find that reminder.")


async def remind_due(ctx: VoiceContext) -> list[Reminder]:
    """Tell first and mark second. Cut off in between, it is told again, which adds nothing."""
    due = await ctx.reminders.due()
    for reminder in due:
        card = ReminderCard(reminder_id=reminder.id, is_due=True)
        await tell(ctx, reminder.owner_id, card, reminder.id, "due")
        await ctx.reminders.mark_fired(reminder.id)
    return due


async def keep_reminding(ctx: VoiceContext) -> None:
    """Runs for as long as the app does."""
    while True:
        try:
            await remind_due(ctx)
        except Exception as error:  # noqa: BLE001
            # Such as a database that is restarting. The next round tries again.
            log.error("reminding failed: %s", type(error).__name__)
        await asyncio.sleep(CHECK_SECONDS)
