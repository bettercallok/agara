"""
Session auth. Akshat owns the real Supabase integration — this is a placeholder
so the nudge/call/reminder/agent endpoints are wire-able today.

Replace `get_current_user` with a dependency that verifies the Supabase JWT in
the Authorization header and returns the user id. Row-level security (section 7
of the SRS) depends on this being correct.
"""
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status


@dataclass(frozen=True)
class CurrentUser:
    id: str
    name: str = "demo"
    language: str = "en"
    timezone: str = "Asia/Kolkata"


# TODO(akshat): swap for a real Supabase JWT verifier.
DEMO_USER = CurrentUser(id="u_demo", name="Gauravi")


def get_current_user(
    x_demo_user: Annotated[str | None, Header(alias="X-Demo-User")] = None,
) -> CurrentUser:
    if x_demo_user:
        return CurrentUser(id=x_demo_user, name=x_demo_user)
    # In dev we accept the demo user even without a header, so the scheduler
    # job can run without a request context.
    return DEMO_USER


def require_current_user(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
    if not user.id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="not signed in")
    return user
