"""A person's own details, and how their agent behaves."""

from dataclasses import dataclass
from datetime import datetime, time
from uuid import UUID

from pydantic import BaseModel

from app.voice.sarvam import Gender


@dataclass(frozen=True)
class Account:
    """Someone who has finished setting up."""

    user_id: UUID
    name: str
    agent_name: str
    language: str
    gender: Gender | None
    phone: str | None
    time_zone: str
    quiet_from: time
    quiet_until: time
    sarvam_agreed_at: datetime


class SetupIn(BaseModel):
    name: str
    agent_name: str
    language: str
    gender: Gender | None = None
    phone: str | None = None
    time_zone: str
    quiet_from: time
    quiet_until: time
    agrees_to_sarvam: bool


class AccountOut(BaseModel):
    name: str
    agent_name: str
    language: str
    gender: Gender | None
    phone: str | None
    time_zone: str
    quiet_from: time
    quiet_until: time


class MeOut(BaseModel):
    user_id: UUID
    # What Google calls them, to fill in the form.
    suggested_name: str
    # Empty until they finish setting up.
    account: AccountOut | None


class LoginOut(BaseModel):
    """What the browser needs before anyone has signed in. Everything here is public."""

    is_demo: bool
    supabase_url: str
    supabase_key: str
