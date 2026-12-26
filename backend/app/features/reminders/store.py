"""What people asked their agent to remind them of, in their own words."""

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID, uuid4

from psycopg import sql
from psycopg.rows import class_row
from psycopg_pool import AsyncConnectionPool

from app.features.moments.models import now
from app.features.thoughts.queries import as_user

# pending: not reminded yet, or no time was said. fired: reminded, and not ticked off yet.
State = Literal["pending", "fired", "done", "cancelled"]
OPEN = ("pending", "fired")
MOST_SHOWN = 50


@dataclass(frozen=True)
class Reminder:
    owner_id: UUID
    what: str
    # Empty when they said no time. It then waits on their list.
    at: datetime | None = None
    state: State = "pending"
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=now)


class ReminderStore(Protocol):
    async def save(self, reminder: Reminder) -> None:
        """Add it. If it is there and still pending, change its words and time."""

    async def get(self, owner_id: UUID, reminder_id: UUID) -> Reminder | None: ...

    async def open(self, owner_id: UUID) -> list[Reminder]:
        """Everything not done yet: by time, then the ones without a time."""

    async def set_state(self, owner_id: UUID, reminder_id: UUID, state: State) -> bool:
        """Only an open one changes. False if there is none."""

    async def due(self) -> list[Reminder]:
        """Everyone's reminders whose time has come. Only for the server's own use."""

    async def mark_fired(self, reminder_id: UUID) -> None: ...


class MemoryReminders:
    """For tests, and for working without a database. Forgets everything on restart."""

    def __init__(self):
        self.rows: dict[UUID, Reminder] = {}

    async def save(self, reminder):
        earlier = self.rows.get(reminder.id)
        if earlier is None:
            self.rows[reminder.id] = reminder
        elif earlier.owner_id == reminder.owner_id and earlier.state == "pending":
            self.rows[reminder.id] = replace(earlier, what=reminder.what, at=reminder.at)

    async def get(self, owner_id, reminder_id):
        row = self.rows.get(reminder_id)
        return row if row and row.owner_id == owner_id else None

    async def open(self, owner_id):
        found = [r for r in self.rows.values() if r.owner_id == owner_id and r.state in OPEN]
        found.sort(key=lambda r: (r.at is None, r.at or r.created_at))
        return found[:MOST_SHOWN]

    async def set_state(self, owner_id, reminder_id, state):
        row = await self.get(owner_id, reminder_id)
        if row is None or row.state not in OPEN:
            return False
        self.rows[reminder_id] = replace(row, state=state)
        return True

    async def due(self):
        return [r for r in self.rows.values() if r.state == "pending" and r.at and r.at <= now()]

    async def mark_fired(self, reminder_id):
        row = self.rows[reminder_id]
        if row.state == "pending":
            self.rows[reminder_id] = replace(row, state="fired")


_COLUMNS = sql.SQL("id, owner_id, what, at, state, created_at")


class PostgresReminders:
    def __init__(self, pool: AsyncConnectionPool):
        self._pool = pool

    async def save(self, reminder):
        async with self._pool.connection() as db:
            await db.execute(
                "insert into reminders (id, owner_id, what, condition, at, state, created_at)"
                " values (%s, %s, %s, %s, %s, %s, %s) on conflict (id) do update"
                " set what = excluded.what, condition = excluded.condition, at = excluded.at,"
                " updated_at = now()"
                " where reminders.owner_id = excluded.owner_id and reminders.state = 'pending'",
                (
                    reminder.id,
                    reminder.owner_id,
                    reminder.what,
                    "at_time" if reminder.at else "whenever",
                    reminder.at,
                    reminder.state,
                    reminder.created_at,
                ),
            )

    async def get(self, owner_id, reminder_id):
        found = await self._read(owner_id, "id = %s", reminder_id)
        return found[0] if found else None

    async def open(self, owner_id):
        return await self._read(
            owner_id,
            "state = any(%s) order by at nulls last, created_at limit %s",
            list(OPEN),
            MOST_SHOWN,
        )

    async def set_state(self, owner_id, reminder_id, state):
        async with self._pool.connection() as db:
            changed = await db.execute(
                "update reminders set state = %s, updated_at = now()"
                " where owner_id = %s and id = %s and state = any(%s)",
                (state, owner_id, reminder_id, list(OPEN)),
            )
            return changed.rowcount == 1

    async def due(self):
        async with self._pool.connection() as db:
            cursor = db.cursor(row_factory=class_row(Reminder))
            await cursor.execute(
                sql.SQL(
                    "select {} from reminders where state = 'pending' and condition = 'at_time'"
                    " and what is not null and at <= now() order by at limit 100"
                ).format(_COLUMNS)
            )
            return await cursor.fetchall()

    async def mark_fired(self, reminder_id):
        async with self._pool.connection() as db:
            await db.execute(
                "update reminders set state = 'fired', updated_at = now()"
                " where id = %s and state = 'pending'",
                (reminder_id,),
            )

    async def _read(self, owner_id: UUID, where: str, *values) -> list[Reminder]:
        query = sql.SQL(
            "select {} from reminders where owner_id = %s and what is not null and " + where
        ).format(_COLUMNS)
        async with as_user(self._pool, owner_id) as db:
            cursor = db.cursor(row_factory=class_row(Reminder))
            await cursor.execute(query, (owner_id, *values))
            return await cursor.fetchall()
