from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.auth import CurrentUser, require_current_user
from app.features.reminders import service
from app.features.reminders.models import CreateReminderRequest, CreateReminderResponse

router = APIRouter(prefix="/v1/reminders", tags=["reminders"])


@router.post("", response_model=CreateReminderResponse)
def create(
    body: CreateReminderRequest,
    user: Annotated[CurrentUser, Depends(require_current_user)],
) -> CreateReminderResponse:
    return service.propose_reminder(
        owner_id=user.id,
        person_id=body.person_id,
        person_name=body.person_name,
        condition=body.condition,
        at=body.at,
    )
