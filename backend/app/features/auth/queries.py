"""Where accounts are kept."""

from dataclasses import asdict, fields, replace
from typing import Protocol
from uuid import UUID

from psycopg import sql
from psycopg.rows import class_row
from psycopg_pool import AsyncConnectionPool

from app.features.thoughts.queries import as_user

from .models import Account

COLUMNS = [field.name for field in fields(Account)]


class AccountStore(Protocol):
    async def get(self, user_id: UUID) -> Account | None: ...

    async def save(self, account: Account) -> Account:
        """Add or change it. The day they first agreed to Sarvam is kept."""


class MemoryAccounts:
    """For tests, and for working without a database. Forgets everything on restart."""

    def __init__(self):
        self.rows: dict[UUID, Account] = {}

    async def get(self, user_id):
        return self.rows.get(user_id)

    async def save(self, account):
        if earlier := self.rows.get(account.user_id):
            account = replace(account, sarvam_agreed_at=earlier.sarvam_agreed_at)
        self.rows[account.user_id] = account
        return account


class PostgresAccounts:
    def __init__(self, pool: AsyncConnectionPool, adds_users: bool = False):
        """`adds_users` is for a plain local Postgres, which Supabase does not fill in."""
        self._pool = pool
        self._adds_users = adds_users

    async def get(self, user_id):
        query = sql.SQL("select {} from profiles where user_id = %s").format(_names(COLUMNS))
        async with as_user(self._pool, user_id) as db:
            cursor = db.cursor(row_factory=class_row(Account))
            await cursor.execute(query, (user_id,))
            return await cursor.fetchone()

    async def save(self, account):
        changing = [name for name in COLUMNS if name not in ("user_id", "sarvam_agreed_at")]
        query = sql.SQL(
            "insert into profiles ({}) values ({})"
            " on conflict (user_id) do update set {}, updated_at = now() returning {}"
        ).format(
            _names(COLUMNS),
            sql.SQL(", ").join(map(sql.Placeholder, COLUMNS)),
            sql.SQL(", ").join(
                sql.SQL("{0} = excluded.{0}").format(sql.Identifier(name)) for name in changing
            ),
            _names(COLUMNS),
        )
        async with self._pool.connection() as db:
            if self._adds_users:
                await db.execute(
                    "insert into auth.users (id) values (%s) on conflict do nothing",
                    (account.user_id,),
                )
            cursor = db.cursor(row_factory=class_row(Account))
            await cursor.execute(query, asdict(account))
            return await cursor.fetchone()


def _names(columns: list[str]) -> sql.Composed:
    return sql.SQL(", ").join(map(sql.Identifier, columns))
