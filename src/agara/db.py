from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from agara.config import get_settings


@lru_cache
def sessionmaker() -> async_sessionmaker[AsyncSession]:
    # One accept can hold up to three connections (person, callback, confirm), so keep headroom.
    engine = create_async_engine(
        get_settings().database_url, pool_size=15, max_overflow=15, pool_pre_ping=True
    )
    return async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with sessionmaker()() as session:
        yield session
