"""
Agent loop stub.

Real version will call sarvam-105b with the Listener prompt + tool schemas,
loop up to 5 steps with tool results, then apply the Reply prompt.

For Day 1 we pattern-match a few common phrases so the flow is end-to-end
testable without Sarvam.

TODO(akshat): swap `handle_chat` for a real multi-step tool loop. The
pattern-matcher below is a drop-in.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from app.core.config import get_settings
from app.features.reminders import service as reminders_service
from app.features.reminders.models import ReminderCondition


@dataclass
class AgentReply:
    text: str
    card: dict | None = None  # {action_id, confirm_text} for proposed writes


_REMIND = re.compile(
    r"remind\s+me\s+to\s+call\s+(?P<name>[A-Za-z][A-Za-z ]+?)\s+when\s+I['’]?m\s+free",
    re.IGNORECASE,
)


def handle_chat(user_id: str, text: str, now: datetime | None = None) -> AgentReply:
    now = now or datetime.now(get_settings().tz)
    stripped = text.strip()

    m = _REMIND.search(stripped)
    if m:
        name = m.group("name").strip().title()
        resp = reminders_service.propose_reminder(
            owner_id=user_id,
            person_id=f"p_{name.lower().replace(' ', '_')}",
            person_name=name,
            condition=ReminderCondition.next_free,
        )
        return AgentReply(
            text=resp.confirm_text,
            card={"action_id": resp.action_id, "confirm_text": resp.confirm_text},
        )

    # Fallback: echo. Sarvam replaces this with a model reply.
    return AgentReply(text="Sorry, I don't understand that yet. Try: 'remind me to call <name> when I'm free'.")
