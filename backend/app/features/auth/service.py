"""The rules for setting up an account and its agent."""

from uuid import UUID
from zoneinfo import ZoneInfo, available_timezones

from app.features.moments.models import now
from app.voice.context import Directory, Person, Profile
from app.voice.errors import NotFound, Refused
from app.voice.languages import NAMES
from app.voice.phone import international

from .models import Account, SetupIn
from .queries import AccountStore

LONGEST_NAME, LONGEST_AGENT_NAME = 40, 24


async def set_up(accounts: AccountStore, user_id: UUID, new: SetupIn) -> Account:
    """Finish setting up, or change it later."""
    if not new.agrees_to_sarvam:
        raise Refused("Your agent needs Sarvam AI to understand you. Please agree to continue.")
    if new.language not in NAMES:
        raise Refused("Choose a language from the list.")
    if new.time_zone not in available_timezones():
        raise Refused("We don't know that time zone.")
    phone = None
    if new.phone and new.phone.strip():
        phone = international(new.phone)
        if phone is None:
            raise Refused("Write your number with its country code, such as +91 98765 43210.")
    return await accounts.save(
        Account(
            user_id=user_id,
            name=_tidy(new.name, LONGEST_NAME, "Tell us your name."),
            agent_name=_tidy(new.agent_name, LONGEST_AGENT_NAME, "Give your agent a name."),
            language=new.language,
            gender=new.gender,
            phone=phone,
            time_zone=new.time_zone,
            quiet_from=new.quiet_from.replace(second=0, microsecond=0, tzinfo=None),
            quiet_until=new.quiet_until.replace(second=0, microsecond=0, tzinfo=None),
            sarvam_agreed_at=now(),
        )
    )


def _tidy(text: str, longest: int, if_empty: str) -> str:
    tidy = " ".join("".join(char if char.isprintable() else " " for char in text).split())
    if not tidy:
        raise Refused(if_empty)
    if len(tidy) > longest:
        raise Refused(f"Names can have up to {longest} letters.")
    return tidy


class NoPeople:
    """Until people can be added. Vaishnavi's circle replaces it in `app/main.py`."""

    async def person(self, owner_id: UUID, person_id: UUID) -> Person | None:
        return None

    async def people(self, owner_id: UUID) -> list[Person]:
        return []

    async def profile(self, owner_id: UUID) -> Profile:
        raise NotFound("We can't find that account.")


class AccountDirectory(Directory):
    """What the chat and voice notes know about someone: their account, and their people."""

    def __init__(self, accounts: AccountStore, circle: Directory):
        self._accounts = accounts
        self._circle = circle

    async def person(self, owner_id: UUID, person_id: UUID) -> Person | None:
        return await self._circle.person(owner_id, person_id)

    async def people(self, owner_id: UUID) -> list[Person]:
        return await self._circle.people(owner_id)

    async def profile(self, owner_id: UUID) -> Profile:
        account = await self._accounts.get(owner_id)
        if account is None:
            # In the demo, Om can ask Riya for a time before anyone has set Riya up.
            return await self._circle.profile(owner_id)
        return Profile(
            name=account.name,
            language=account.language,
            gender=account.gender,
            phone=account.phone,
            time_zone=ZoneInfo(account.time_zone),
            quiet_hours=(account.quiet_from, account.quiet_until),
        )
