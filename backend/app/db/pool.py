"""The app's connections to Postgres."""

from psycopg_pool import AsyncConnectionPool


def make_pool(url: str) -> AsyncConnectionPool:
    """Open it when the app starts, with `async with pool:`."""
    return AsyncConnectionPool(
        url,
        open=False,
        min_size=1,
        max_size=10,
        # Replaces connections that died while idle, such as after a database restart.
        check=AsyncConnectionPool.check_connection,
        # Supabase's shared connection (port 6543) does not support prepared statements.
        kwargs={"prepare_threshold": None},
    )
