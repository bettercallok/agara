"""
Session auth. Akshat owns the real Supabase integration — this is a placeholder
so the nudge/call/reminder endpoints are wire-able today.

Replace `get_current_user` with a dependency that verifies the Supabase JWT in
the Authorization header and returns the user's UUID. Row-level security (SRS
§7) depends on this being correct.
"""
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, status

# A deterministic UUID for the dev demo user; never issued to a real account.
DEMO_USER_ID: UUID = UUID("00000000-0000-0000-0000-00000000de40")


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    name: str = "demo"
    language: str = "en"
    timezone: str = "Asia/Kolkata"


DEMO_USER = CurrentUser(id=DEMO_USER_ID, name="Gauravi")


def get_current_user(
    x_demo_user: Annotated[str | None, Header(alias="X-Demo-User")] = None,
) -> CurrentUser:
    if x_demo_user:
        try:
            return CurrentUser(id=UUID(x_demo_user), name="demo")
        except ValueError as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="X-Demo-User must be a UUID",
            ) from e
    # In dev we accept the demo user even without a header, so the scheduler
    # job can run without a request context.
    return DEMO_USER


def require_current_user(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
    if not user.id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="not signed in")
    return user
