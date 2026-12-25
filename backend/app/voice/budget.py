"""A limit on what we spend on Sarvam in a day.

Over the limit the AI stops and everything else goes on: the real voice still plays, and the
chat still lets people tap a name. The costs are Sarvam's list prices, counted before each call.
"""

from datetime import date, datetime
from typing import Protocol
from zoneinfo import ZoneInfo

from psycopg_pool import AsyncConnectionPool

INDIA = ZoneInfo("Asia/Kolkata")

# In paise, from https://docs.sarvam.ai/api/pricing on 25 December 2026.
LISTEN = 25  # up to 30 seconds at Rs 0.49 a minute
UNDERSTAND = 3  # about 1,500 tokens in and 200 out
PER_100_LETTERS = 20  # translating, and reading aloud


def letters(text: str) -> int:
    return max(1, round(len(text) * PER_100_LETTERS / 100))


class SpendStore(Protocol):
    async def add(self, day: date, paise: int, limit: int) -> bool:
        """Count this cost. False if it would go over the limit, and then nothing is counted."""


class MemorySpend:
    def __init__(self):
        self.days: dict[date, int] = {}

    async def add(self, day, paise, limit):
        total = self.days.get(day, 0) + paise
        if total > limit:
            return False
        self.days[day] = total
        return True


class PostgresSpend:
    def __init__(self, pool: AsyncConnectionPool):
        self._pool = pool

    async def add(self, day, paise, limit):
        if paise > limit:
            return False
        async with self._pool.connection() as db:
            # One statement, so two calls at the same moment cannot both slip under the limit.
            cursor = await db.execute(
                "insert into ai_spend as spend (day, paise) values (%s, %s)"
                " on conflict (day) do update set paise = spend.paise + excluded.paise"
                " where spend.paise + excluded.paise <= %s",
                (day, paise, limit),
            )
            return cursor.rowcount == 1


class DailyLimit:
    def __init__(self, store: SpendStore, rupees: int):
        self._store, self._limit = store, rupees * 100

    async def allows(self, paise: int) -> bool:
        return await self._store.add(datetime.now(INDIA).date(), paise, self._limit)
