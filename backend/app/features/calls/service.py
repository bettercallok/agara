"""
Call flow (SRS flow A, steps 4-6).

start_call: builds the dialler / wa.me link and logs the open call.
record_result: user said yes/no.
build_link: pure, so it's easy to test.
"""
from __future__ import annotations

from datetime import datetime
from urllib.parse import quote

from app.core.config import get_settings
from app.features.calls import queries
from app.features.calls.models import CallChannel, CallLog, StartCallResponse
from app.features.nudges import service as nudge_service


def build_link(channel: CallChannel, phone: str, message: str | None = None) -> str:
    """tel:+91... or https://wa.me/91XXXXXXXXXX?text=..."""
    digits = "".join(ch for ch in phone if ch.isdigit() or ch == "+")
    if channel == CallChannel.phone:
        return f"tel:{digits}"
    only_digits = digits.lstrip("+")
    url = f"https://wa.me/{only_digits}"
    if message:
        url += f"?text={quote(message)}"
    return url


def start_call(
    owner_id: str,
    person_id: str,
    person_name: str,
    channel: CallChannel,
    phone: str,
    nudge_id: str | None = None,
) -> StartCallResponse:
    log = CallLog(
        owner_id=owner_id,
        person_id=person_id,
        person_name=person_name,
        channel=channel,
        started_at=datetime.now(get_settings().tz),
    )
    queries.put(log)
    if nudge_id:
        nudge_service.mark_acted(owner_id, nudge_id)
    return StartCallResponse(call_id=log.id, link=build_link(channel, phone))


def record_result(owner_id: str, call_id: str, talked: bool) -> CallLog | None:
    c = queries.get(call_id)
    if c is None or c.owner_id != owner_id:
        return None
    return queries.set_talked(call_id, talked)
