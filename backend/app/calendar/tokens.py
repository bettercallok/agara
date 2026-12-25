"""
Calendar OAuth token store.

In-memory for dev + tests; swap for Postgres (migration 0020_calendar_accounts.sql)
when Akshat's session wiring lands.

TokenStore.access_token(user_id) is the callback plugged into GoogleCalendars.
It transparently refreshes an expired token using the stored refresh_token.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID


@dataclass
class GoogleAccount:
    user_id: UUID
    email: str | None
    refresh_token: str
    access_token: str
    expires_at: datetime


@dataclass
class MemoryTokenStore:
    """Dev / test store. Not thread-safe; FastAPI dev server is single-threaded."""

    client_id: str
    client_secret: str
    accounts: dict[UUID, GoogleAccount] = field(default_factory=dict)

    def save(
        self, user_id: UUID, email: str | None, refresh_token: str,
        access_token: str, expires_in: int,
    ) -> None:
        self.accounts[user_id] = GoogleAccount(
            user_id=user_id,
            email=email,
            refresh_token=refresh_token,
            access_token=access_token,
            expires_at=datetime.now(UTC) + timedelta(seconds=expires_in - 60),
        )

    async def access_token(self, user_id: UUID) -> str | None:
        """Returns a fresh access token or None if this user hasn't connected."""
        account = self.accounts.get(user_id)
        if account is None:
            return None
        if datetime.now(UTC) < account.expires_at:
            return account.access_token

        from app.calendar.google_oauth import refresh_access_token
        new = await refresh_access_token(
            self.client_id, self.client_secret, account.refresh_token,
        )
        account.access_token = new.access_token
        account.expires_at = datetime.now(UTC) + timedelta(seconds=new.expires_in - 60)
        if new.refresh_token:
            account.refresh_token = new.refresh_token
        return account.access_token

    async def email(self, user_id: UUID) -> str | None:
        account = self.accounts.get(user_id)
        return account.email if account else None
