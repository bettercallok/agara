"""Whose requests someone's agent may agree to by itself. Off until they turn it on."""

from typing import Protocol
from uuid import UUID

from psycopg_pool import AsyncConnectionPool


class AllowedStore(Protocol):
    async def has(self, owner_id: UUID, other_id: UUID) -> bool:
        """Whether the owner's agent may say yes to this other person."""

    async def add(self, owner_id: UUID, other_id: UUID) -> None: ...

    async def remove(self, owner_id: UUID, other_id: UUID) -> None: ...


class MemoryAllowed:
    """For tests, and for working without a database. Forgets everything on restart."""

    def __init__(self):
        self.rows: set[tuple[UUID, UUID]] = set()

    async def has(self, owner_id, other_id):
        return (owner_id, other_id) in self.rows

    async def add(self, owner_id, other_id):
        self.rows.add((owner_id, other_id))

    async def remove(self, owner_id, other_id):
        self.rows.discard((owner_id, other_id))


class PostgresAllowed:
    def __init__(self, pool: AsyncConnectionPool):
        self._pool = pool

    async def has(self, owner_id, other_id):
        async with self._pool.connection() as db:
            cursor = await db.execute(
                "select 1 from agent_allowed where owner_id = %s and other_id = %s",
                (owner_id, other_id),
            )
            return await cursor.fetchone() is not None

    async def add(self, owner_id, other_id):
        async with self._pool.connection() as db:
            await db.execute(
                "insert into agent_allowed (owner_id, other_id) values (%s, %s)"
                " on conflict do nothing",
                (owner_id, other_id),
            )

    async def remove(self, owner_id, other_id):
        async with self._pool.connection() as db:
            await db.execute(
                "delete from agent_allowed where owner_id = %s and other_id = %s",
                (owner_id, other_id),
            )
