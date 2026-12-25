"""Guest links. Server only: no signed-in user can read this table, not even the owner."""

from dataclasses import asdict, fields, replace
from typing import Protocol
from uuid import UUID

from psycopg import sql
from psycopg.rows import class_row
from psycopg_pool import AsyncConnectionPool

from app.features.thoughts.models import now

from .models import GuestLink

COLUMNS = [f.name for f in fields(GuestLink)]


class GuestLinkStore(Protocol):
    async def add(self, link: GuestLink) -> None: ...

    async def find(self, token_hash: str) -> GuestLink | None: ...

    async def revoke(self, owner_id: UUID, thought_id: UUID) -> None:
        """Stop every link to this thought."""

    async def share_phone(self, owner_id: UUID, thought_id: UUID, is_shared: bool) -> None:
        """Show or hide the sender's number on every link to this thought."""


class MemoryGuestLinks:
    def __init__(self):
        self.rows: dict[str, GuestLink] = {}

    async def add(self, link):
        self.rows[link.token_hash] = link

    async def find(self, token_hash):
        return self.rows.get(token_hash)

    async def revoke(self, owner_id, thought_id):
        self._change(owner_id, thought_id, revoked_at=now())

    async def share_phone(self, owner_id, thought_id, is_shared):
        self._change(owner_id, thought_id, share_phone=is_shared)

    def _change(self, owner_id, thought_id, **changes):
        for key, link in self.rows.items():
            if (link.owner_id, link.thought_id) == (owner_id, thought_id) and not link.revoked_at:
                self.rows[key] = replace(link, **changes)


class PostgresGuestLinks:
    def __init__(self, pool: AsyncConnectionPool):
        self._pool = pool

    async def add(self, link):
        query = sql.SQL("insert into guest_links ({}) values ({})").format(
            sql.SQL(", ").join(map(sql.Identifier, COLUMNS)),
            sql.SQL(", ").join(map(sql.Placeholder, COLUMNS)),
        )
        async with self._pool.connection() as db:
            await db.execute(query, asdict(link))

    async def find(self, token_hash):
        query = sql.SQL("select {} from guest_links where token_hash = %s").format(
            sql.SQL(", ").join(map(sql.Identifier, COLUMNS))
        )
        async with self._pool.connection() as db:
            cursor = db.cursor(row_factory=class_row(GuestLink))
            await cursor.execute(query, (token_hash,))
            return await cursor.fetchone()

    async def revoke(self, owner_id, thought_id):
        async with self._pool.connection() as db:
            await db.execute(
                "update guest_links set revoked_at = now()"
                " where owner_id = %s and thought_id = %s and revoked_at is null",
                (owner_id, thought_id),
            )

    async def share_phone(self, owner_id, thought_id, is_shared):
        async with self._pool.connection() as db:
            await db.execute(
                "update guest_links set share_phone = %s"
                " where owner_id = %s and thought_id = %s and revoked_at is null",
                (is_shared, owner_id, thought_id),
            )
