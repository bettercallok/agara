"""
Create/fire reminders (SRS U3, flow B).

The user says "remind me to call Dadi when I'm free". We propose an action,
the user confirms, and the Reminder is saved. The scheduler fires it in the
next free slot and the fire path produces a nudge (SRS flow B, step 5).
"""
from __future__ import annotations

from datetime import datetime

from app.calendar.slots import FreeSlot
from app.core.config import get_settings
from app.core.matching import contains_now
from app.core.rhythm import PersonRhythm, Rhythm
from app.features.actions import service as actions
from app.features.nudges import service as nudges
from app.features.reminders import queries
from app.features.reminders.models import (
    CreateReminderResponse,
    Reminder,
    ReminderCondition,
    ReminderState,
)

TOOL = "reminders.create"


def _executor(owner_id: str, args: dict) -> dict:
    # Executes the write once the user confirms the pending action.
    now = datetime.now(get_settings().tz)
    r = Reminder(
        owner_id=owner_id,
        person_id=args["person_id"],
        person_name=args["person_name"],
        condition=ReminderCondition(args["condition"]),
        at=datetime.fromisoformat(args["at"]) if args.get("at") else None,
        created_at=now,
    )
    queries.put(r)
    return {"reminder_id": r.id}


# Register the executor at import time so actions.service can run it.
actions.register_executor(TOOL, _executor)


def propose_reminder(
    owner_id: str,
    person_id: str,
    person_name: str,
    condition: ReminderCondition = ReminderCondition.next_free,
    at: datetime | None = None,
) -> CreateReminderResponse:
    args = {
        "person_id": person_id,
        "person_name": person_name,
        "condition": condition.value,
        "at": at.isoformat() if at else None,
    }
    if condition == ReminderCondition.next_free:
        confirm_text = f"Remind you to call {person_name} at your next free time?"
    else:
        confirm_text = f"Remind you to call {person_name} on {at:%d %b %H:%M}?"
    action_id = actions.propose_action(
        owner_id=owner_id, tool=TOOL, arguments=args, confirm_text=confirm_text
    )
    return CreateReminderResponse(action_id=action_id, confirm_text=confirm_text)


def fire_due_reminders(owner_id: str, free_slots: list[FreeSlot], now: datetime) -> list[str]:
    """Scheduler calls this each tick. Returns the ids of nudges created."""
    nudge_ids: list[str] = []
    for r in list(queries.pending_for_owner(owner_id)):
        should_fire = False
        if r.condition == ReminderCondition.next_free:
            # Reminders you set ignore the daily nudge limit (SRS flow B, §5).
            if contains_now(free_slots, now):
                should_fire = True
        elif r.condition == ReminderCondition.at_time:
            if r.at is not None and r.at <= now:
                should_fire = True
        if should_fire:
            person = PersonRhythm(
                person_id=r.person_id, name=r.person_name, rhythm=Rhythm.weekly
            )
            nudge = nudges.create_nudge(
                owner_id, person, reason=f"you asked to be reminded to call {r.person_name}",
                now=now,
            )
            queries.set_state(r.id, ReminderState.fired)
            nudge_ids.append(nudge.id)
    return nudge_ids
