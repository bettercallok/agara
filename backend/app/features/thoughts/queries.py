"""Where thoughts are kept. Every call names the owner, and only sees that owner's rows."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict, fields, replace
from typing import Any, Protocol
from uuid import UUID

from psycopg import AsyncConnection, sql
from psycopg.rows import class_row
from psycopg_pool import AsyncConnectionPool

from .models import Thought, now

COLUMNS = [f.name for f in fields(Thought)]


class ThoughtStore(Protocol):
    async def add(self, thought: Thought) -> bool:
        """Save it. False if it was already there, and then nothing changes."""

    async def get(self, owner_id: UUID, thought_id: UUID) -> Thought | None: ...

    async def list(
        self, owner_id: UUID, person_id: UUID | None = None, reply_to: UUID | None = None
    ) -> list[Thought]: ...

    async def update(
        self, owner_id: UUID, thought_id: UUID, changes: dict[str, Any], revision: int | None = None
    ) -> Thought | None:
        """Change some fields. With `revision`, does nothing if the words were redone since."""


class MemoryThoughts:
    """For tests, and for working without a database. Forgets everything on restart."""

    def __init__(self):
        self.rows: dict[UUID, Thought] = {}

    async def add(self, thought):
        return self.rows.setdefault(thought.id, thought) is thought

    async def get(self, owner_id, thought_id):
        row = self.rows.get(thought_id)
        return row if row and row.owner_id == owner_id else None

    async def list(self, owner_id, person_id=None, reply_to=None):
        found = [
            row
            for row in self.rows.values()
            if row.owner_id == owner_id
            and person_id in (None, row.person_id)
            and reply_to in (None, row.reply_to)
        ]
        return sorted(found, key=lambda row: row.created_at, reverse=True)[:100]

    async def update(self, owner_id, thought_id, changes, revision=None):
        row = await self.get(owner_id, thought_id)
        if row is None or revision not in (None, row.revision):
            return None
        self.rows[thought_id] = replace(row, **changes, updated_at=now())
        return self.rows[thought_id]


@asynccontextmanager
async def as_user(pool: AsyncConnectionPool, user_id: UUID) -> AsyncIterator[AsyncConnection]:
    """A transaction where Supabase's row rules apply, as if this user had connected."""
    async with pool.connection() as connection, connection.transaction():
        await connection.execute("set local role authenticated")
        await connection.execute(
            "select set_config('request.jwt.claims', %s, true)",
            (json.dumps({"sub": str(user_id), "role": "authenticated"}),),
        )
        yield connection


class PostgresThoughts:
    def __init__(self, pool: AsyncConnectionPool):
        self._pool = pool

    async def add(self, thought):
        insert = sql.SQL(
            "insert into thoughts ({}) values ({}) on conflict (id) do nothing"
        ).format(
            sql.SQL(", ").join(map(sql.Identifier, COLUMNS)),
            sql.SQL(", ").join(map(sql.Placeholder, COLUMNS)),
        )
        async with as_user(self._pool, thought.owner_id) as db:
            return (await db.execute(insert, asdict(thought))).rowcount == 1

    async def get(self, owner_id, thought_id):
        async with as_user(self._pool, owner_id) as db:
            cursor = db.cursor(row_factory=class_row(Thought))
            await cursor.execute(self._select("owner_id = %s and id = %s"), (owner_id, thought_id))
            return await cursor.fetchone()

    async def list(self, owner_id, person_id=None, reply_to=None):
        where = (
            "owner_id = %s and (%s::uuid is null or person_id = %s)"
            " and (%s::uuid is null or reply_to = %s) order by created_at desc limit 100"
        )
        async with as_user(self._pool, owner_id) as db:
            cursor = db.cursor(row_factory=class_row(Thought))
            await cursor.execute(
                self._select(where), (owner_id, person_id, person_id, reply_to, reply_to)
            )
            return await cursor.fetchall()

    async def update(self, owner_id, thought_id, changes, revision=None):
        values = {**changes, "updated_at": now()}
        query = sql.SQL(
            "update thoughts set {} where owner_id = %(_owner)s and id = %(_id)s"
            " and (%(_revision)s::int is null or revision = %(_revision)s) returning {}"
        ).format(
            sql.SQL(", ").join(
                sql.SQL("{} = {}").format(sql.Identifier(name), sql.Placeholder(name))
                for name in values
            ),
            sql.SQL(", ").join(map(sql.Identifier, COLUMNS)),
        )
        params = {**values, "_owner": owner_id, "_id": thought_id, "_revision": revision}
        async with as_user(self._pool, owner_id) as db:
            cursor = db.cursor(row_factory=class_row(Thought))
            await cursor.execute(query, params)
            return await cursor.fetchone()

    @staticmethod
    def _select(where: str) -> sql.Composed:
        return sql.SQL("select {} from thoughts where " + where).format(
            sql.SQL(", ").join(map(sql.Identifier, COLUMNS))
        )
