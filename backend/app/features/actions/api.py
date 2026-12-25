from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.auth import CurrentUser, require_current_user
from app.features.actions import service
from app.features.actions.models import Action, ConfirmResponse

router = APIRouter(prefix="/v1/actions", tags=["actions"])


@router.get("/{action_id}", response_model=Action)
def get_action(
    action_id: UUID, user: Annotated[CurrentUser, Depends(require_current_user)]
) -> Action:
    return service.get_action(user.id, action_id)


@router.post("/{action_id}/confirm", response_model=ConfirmResponse)
def confirm(
    action_id: UUID, user: Annotated[CurrentUser, Depends(require_current_user)]
) -> ConfirmResponse:
    a = service.confirm_action(user.id, action_id)
    return ConfirmResponse(id=a.id, state=a.state, result=a.result)


@router.post("/{action_id}/reject", response_model=ConfirmResponse)
def reject(
    action_id: UUID, user: Annotated[CurrentUser, Depends(require_current_user)]
) -> ConfirmResponse:
    a = service.reject_action(user.id, action_id)
    return ConfirmResponse(id=a.id, state=a.state, result=a.result)
