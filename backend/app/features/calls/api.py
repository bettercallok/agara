from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.core.auth import CurrentUser, require_current_user
from app.features.calls import service
from app.features.calls.models import (
    CallLog,
    RecordResultRequest,
    StartCallRequest,
    StartCallResponse,
)

router = APIRouter(prefix="/calls", tags=["calls"])


# TODO(vaishnavi): once /people is live, look up person_name + phone server-side
# from person_id instead of taking them in the request body. For now the
# frontend passes them so the flow is end-to-end testable.
class _StartCallInputWithPerson(StartCallRequest):
    person_name: str = "unknown"


@router.post("", response_model=StartCallResponse)
def start(
    body: _StartCallInputWithPerson,
    user: Annotated[CurrentUser, Depends(require_current_user)],
) -> StartCallResponse:
    if not body.phone:
        raise HTTPException(status_code=400, detail="phone is required (stub)")
    return service.start_call(
        owner_id=user.id,
        person_id=body.person_id,
        person_name=body.person_name,
        channel=body.channel,
        phone=body.phone,
        nudge_id=body.nudge_id,
    )


@router.patch("/{call_id}", response_model=CallLog)
def record(
    call_id: str,
    body: RecordResultRequest,
    user: Annotated[CurrentUser, Depends(require_current_user)],
) -> CallLog:
    log = service.record_result(user.id, call_id, body.talked)
    if log is None:
        raise HTTPException(status_code=404, detail="not found")
    return log
