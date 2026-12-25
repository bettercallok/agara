from dataclasses import asdict
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from app.core.auth import CurrentUser, get_current_user
from app.core.config import get_settings

from . import service
from .models import Account, AccountOut, LoginOut, MeOut, SetupIn
from .queries import AccountStore

router = APIRouter(prefix="/v1", tags=["account"])


def get_accounts(request: Request) -> AccountStore:
    return request.app.state.accounts


Accounts = Annotated[AccountStore, Depends(get_accounts)]
Me = Annotated[CurrentUser, Depends(get_current_user)]


async def ready_user(me: Me, accounts: Accounts) -> UUID:
    """Someone who has finished setting up. Before that, they have not agreed to Sarvam yet."""
    if await accounts.get(me.id) is None:
        raise HTTPException(403, "Finish setting up your agent first.")
    return me.id


@router.get("/login")
async def how_to_sign_in() -> LoginOut:
    settings = get_settings()
    return LoginOut(
        is_demo=settings.has_demo_login,
        supabase_url=settings.supabase_url,
        supabase_key=settings.supabase_publishable_key,
    )


@router.get("/me")
async def show_me(me: Me, accounts: Accounts) -> MeOut:
    return _show(me, await accounts.get(me.id))


@router.put("/me")
async def set_up(me: Me, accounts: Accounts, new: SetupIn) -> MeOut:
    return _show(me, await service.set_up(accounts, me.id, new))


def _show(me: CurrentUser, account: Account | None) -> MeOut:
    return MeOut(
        user_id=me.id,
        suggested_name=me.name,
        account=AccountOut.model_validate(asdict(account)) if account else None,
    )
