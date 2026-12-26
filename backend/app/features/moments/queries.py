"""Where moments are kept. Server only for writing, as either of two people may change one."""

from dataclasses import asdict, fields, replace
from datetime import datetime
from typing import Protocol
from uuid import UUID

from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from .models import LONGEST, Moment, Window, now

COLUMNS = [f.name for f in fields(Moment)]


class MomentStore(Protocol):
    async def add(self, moment: Moment) -> bool:
        """Save it. False if it was already there, and then nothing changes."""

    async def get(self, moment_id: UUID) -> Moment | None: ...

    async def for_thought(self, thought_id: UUID) -> Moment | None:
        """The request that this thought was sent along with."""

    async def agreed(self, user_id: UUID) -> list[Moment]:
        """What this person has agreed to, with either of the two asking, and is still ahead."""

    async def agree(self, moment_id: UUID, start: datetime) -> Moment | None:
        """Settle on a time that is on offer. None if it was already settled or stopped, or if
        other times are on offer by now: the first answer wins."""

    async def next_round(self, moment: Moment, gives_up: datetime | None = None) -> Moment | None:
        """Save its new times as the round after `moment.round`. None if it was settled, stopped
        or moved on since. `gives_up` is the agreed time this replaces, if there is one."""

    async def withdraw(self, moment_id: UUID) -> Moment | None:
        """Call it off, also when a time is agreed. None if it was over already."""

    async def close(self, moment_id: UUID) -> Moment | None:
        """It didn't work out this time. None if it was already settled or stopped."""

    async def set_join_url(self, moment_id: UUID, url: str) -> Moment | None:
        """Add the link for an agreed time."""


class MemoryMoments:
    """For tests, and for working without a database. Forgets everything on restart."""

    def __init__(self):
        self.rows: dict[UUID, Moment] = {}

    async def add(self, moment):
        return self.rows.setdefault(moment.id, moment) is moment

    async def get(self, moment_id):
        return self.rows.get(moment_id)

    async def for_thought(self, thought_id):
        return next((row for row in self.rows.values() if row.thought_id == thought_id), None)

    async def agreed(self, user_id):
        return [
            row
            for row in self.rows.values()
            if row.state == "agreed"
            and user_id in (row.asker_id, row.other_id)
            and row.chosen_start > now() - LONGEST
        ]

    async def agree(self, moment_id, start):
        row = self.rows.get(moment_id)
        if row is None or start not in row.options:
            return None
        return self._change(moment_id, _OPEN, state="agreed", chosen_start=start)

    async def next_round(self, moment, gives_up=None):
        row = self.rows.get(moment.id)
        if row is None or (row.round, row.chosen_start) != (moment.round, gives_up):
            return None
        changes = {name: getattr(moment, name) for name in _ROUND}
        changes |= {"round": moment.round + 1, "moved_from": gives_up or row.moved_from}
        return self._change(moment.id, _LIVE, **changes, chosen_start=None, join_url=None)

    async def withdraw(self, moment_id):
        row = self.rows.get(moment_id)
        changes = {"moved_from": row and (row.chosen_start or row.moved_from)}
        changes |= {"state": "withdrawn", "chosen_start": None, "join_url": None}
        return self._change(moment_id, _LIVE, **changes)

    async def close(self, moment_id):
        return self._change(moment_id, _OPEN, state="closed")

    async def set_join_url(self, moment_id, url):
        return self._change(moment_id, ("agreed",), join_url=url)

    def _change(self, moment_id, states, **changes):
        row = self.rows.get(moment_id)
        if row is None or row.state not in states:
            return None
        self.rows[moment_id] = replace(row, **changes, updated_at=now())
        return self.rows[moment_id]


_OPEN = ("looking", "asking", "suggesting")
_LIVE = (*_OPEN, "agreed")
# What a new round may change.
_ROUND = ("state", "windows", "options", "refused", "expires_at")


class PostgresMoments:
    def __init__(self, pool: AsyncConnectionPool):
        self._pool = pool

    async def add(self, moment):
        query = sql.SQL("insert into moments ({}) values ({}) on conflict (id) do nothing").format(
            _names(COLUMNS), sql.SQL(", ").join(map(sql.Placeholder, COLUMNS))
        )
        async with self._pool.connection() as db:
            values = asdict(moment) | {"windows": _json(moment.windows)}
            return (await db.execute(query, values)).rowcount == 1

    async def get(self, moment_id):
        return await self._one("select {} from moments where id = %s", moment_id)

    async def for_thought(self, thought_id):
        return await self._one("select {} from moments where thought_id = %s", thought_id)

    async def agreed(self, user_id):
        return await self._all(
            "select {} from moments where state = 'agreed' and %s in (asker_id, other_id)"
            " and chosen_start > %s",
            user_id,
            now() - LONGEST,
        )

    async def agree(self, moment_id, start):
        return await self._one(
            "update moments set state = 'agreed', chosen_start = %s, updated_at = now()"
            " where id = %s and state = any(%s) and %s = any(options) returning {}",
            start,
            moment_id,
            list(_OPEN),
            start,
        )

    async def next_round(self, moment, gives_up=None):
        return await self._one(
            "update moments set state = %s, windows = %s, options = %s, refused = %s,"
            " expires_at = %s, round = round + 1, updated_at = now(),"
            " moved_from = coalesce(chosen_start, moved_from), chosen_start = null, join_url = null"
            " where id = %s and state = any(%s) and round = %s"
            " and chosen_start is not distinct from %s::timestamptz returning {}",
            moment.state,
            _json(moment.windows),
            moment.options,
            moment.refused,
            moment.expires_at,
            moment.id,
            list(_LIVE),
            moment.round,
            gives_up,
        )

    async def withdraw(self, moment_id):
        return await self._one(
            "update moments set state = 'withdrawn', updated_at = now(),"
            " moved_from = coalesce(chosen_start, moved_from), chosen_start = null, join_url = null"
            " where id = %s and state = any(%s) returning {}",
            moment_id,
            list(_LIVE),
        )

    async def close(self, moment_id):
        return await self._one(
            "update moments set state = 'closed', updated_at = now()"
            " where id = %s and state = any(%s) returning {}",
            moment_id,
            list(_OPEN),
        )

    async def set_join_url(self, moment_id, url):
        return await self._one(
            "update moments set join_url = %s, updated_at = now()"
            " where id = %s and state = 'agreed' returning {}",
            url,
            moment_id,
        )

    async def _one(self, query: str, *values) -> Moment | None:
        found = await self._all(query, *values)
        return found[0] if found else None

    async def _all(self, query: str, *values) -> list[Moment]:
        async with self._pool.connection() as db:
            cursor = db.cursor(row_factory=dict_row)
            await cursor.execute(sql.SQL(query).format(_names(COLUMNS)), values)
            return [_moment(row) for row in await cursor.fetchall()]


def _json(windows: list[Window]) -> Jsonb:
    return Jsonb([{"start": w.start.isoformat(), "end": w.end.isoformat()} for w in windows])


def _moment(row: dict) -> Moment:
    windows = [
        Window(datetime.fromisoformat(w["start"]), datetime.fromisoformat(w["end"]))
        for w in row["windows"]
    ]
    return Moment(**row | {"windows": windows})


def _names(columns: list[str]) -> sql.Composed:
    return sql.SQL(", ").join(map(sql.Identifier, columns))
