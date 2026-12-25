from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.core.auth import CurrentUser, require_current_user
from app.features.nudges import queries, service
from app.features.nudges.models import NudgeView

router = APIRouter(prefix="/v1/nudges", tags=["nudges"])


@router.get("/{nudge_id}", response_model=NudgeView)
def get_nudge(
    nudge_id: UUID, user: Annotated[CurrentUser, Depends(require_current_user)]
) -> NudgeView:
    n = queries.get(nudge_id)
    if n is None or n.owner_id != user.id:
        raise HTTPException(status_code=404, detail="not found")
    opened = service.mark_opened(user.id, nudge_id) or n
    return NudgeView(
        id=opened.id, person_name=opened.person_name, reason=opened.reason,
        created_at=opened.created_at, state=opened.state,
    )


@router.get("", response_model=list[NudgeView])
def list_nudges(user: Annotated[CurrentUser, Depends(require_current_user)]) -> list[NudgeView]:
    out = [
        NudgeView(
            id=n.id, person_name=n.person_name, reason=n.reason,
            created_at=n.created_at, state=n.state,
        )
        for n in queries.latest_for_owner(user.id)
    ]
    out.sort(key=lambda n: n.created_at, reverse=True)
    return out
