import asyncio
from datetime import date

import pytest

from app.db.pool import make_pool
from app.voice.budget import DailyLimit, MemorySpend, PostgresSpend, letters

DAY = date(2026, 12, 25)


def test_spending_stops_at_the_limit_and_starts_again_the_next_day():
    async def go():
        store = MemorySpend()
        assert await store.add(DAY, 60, 100) is True
        assert await store.add(DAY, 60, 100) is False
        # What was refused is not counted, so a smaller call still fits.
        assert await store.add(DAY, 40, 100) is True
        assert await store.add(date(2026, 12, 26), 60, 100) is True

    asyncio.run(go())


def test_the_limit_is_in_rupees():
    limit = DailyLimit(MemorySpend(), rupees=1)
    assert asyncio.run(limit.allows(100)) is True
    assert asyncio.run(limit.allows(1)) is False


@pytest.mark.parametrize("count, paise", [(0, 1), (100, 20), (1000, 200)])
def test_letters_cost_what_the_price_list_says(count, paise):
    assert letters("a" * count) == paise


def test_many_calls_at_once_cannot_slip_past_the_limit(database_url):
    async def go():
        async with make_pool(database_url) as pool:
            store = PostgresSpend(pool)
            assert await store.add(DAY, 200, 100) is False
            allowed = await asyncio.gather(*(store.add(DAY, 30, 100) for _ in range(20)))
            assert sum(allowed) == 3

    asyncio.run(go())
