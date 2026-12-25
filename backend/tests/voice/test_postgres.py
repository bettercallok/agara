"""The real migrations, row rules and queries.

Needs an empty throwaway database, because it is wiped first:
    docker run --rm -d -e POSTGRES_PASSWORD=test -p 55432:5432 postgres:17-alpine
    TEST_DATABASE_URL=postgresql://postgres:test@localhost:55432/postgres uv run pytest
"""

import asyncio
import os
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg_pool import AsyncConnectionPool

from app.features.guest.models import GuestLink
from app.features.guest.queries import PostgresGuestLinks
from app.features.thoughts.models import Thought, now
from app.features.thoughts.queries import PostgresThoughts, as_user

from ..conftest import DADI, OM, RIYA

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

HERE = Path(__file__).parent
MIGRATIONS = HERE.parents[1] / "db" / "migrations"
OURS = ["thoughts.sql", "thoughts_links.sql"]


@pytest.fixture(autouse=True)
def database():
    with psycopg.connect(URL, autocommit=True) as db:
        db.execute("drop schema if exists auth, storage, public cascade; create schema public")
        db.execute((HERE / "supabase_stub.sql").read_text())
        for name in OURS:
            db.execute((MIGRATIONS / name).read_text())
        db.execute("insert into auth.users values (%s), (%s)", (OM, RIYA))


def with_pool(work):
    async def go():
        async with AsyncConnectionPool(URL, open=False) as pool:
            return await work(pool)

    return asyncio.run(go())


def line(**fields) -> Thought:
    row = {"id": uuid4(), "owner_id": OM, "person_id": DADI.id, "kind": "text", "words": "hello"}
    return Thought(**(row | fields))


def test_thoughts_round_trip():
    thought = line()
    reply = line(from_side="them", reply_to=thought.id)

    async def work(pool):
        store = PostgresThoughts(pool)
        assert await store.add(thought) is True
        assert await store.add(thought) is False
        await store.add(reply)
        assert await store.get(OM, thought.id) == thought
        assert [t.id for t in await store.list(OM, reply_to=thought.id)] == [reply.id]
        assert len(await store.list(OM, person_id=DADI.id)) == 2

        changed = await store.update(OM, thought.id, {"words": "new", "revision": 2}, 1)
        assert changed.words == "new" and changed.updated_at > thought.updated_at
        # A slow job from before the correction changes nothing.
        assert await store.update(OM, thought.id, {"words": "old"}, 1) is None

    with_pool(work)


def test_row_rules_hold_even_for_a_query_that_forgets_the_owner():
    thought = line()

    async def work(pool):
        await PostgresThoughts(pool).add(thought)
        async with as_user(pool, RIYA) as db:
            assert await (await db.execute("select * from thoughts")).fetchall() == []
            assert (await db.execute("update thoughts set words = 'x'")).rowcount == 0
            assert (await db.execute("delete from thoughts")).rowcount == 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            async with as_user(pool, RIYA) as db:
                await db.execute(
                    "insert into thoughts (id, owner_id, person_id, from_side, kind, words,"
                    " words_state) values (%s, %s, %s, 'me', 'text', 'fake', 'ready')",
                    (uuid4(), OM, DADI.id),
                )

    with_pool(work)


def test_guest_links_are_for_the_server_only():
    thought = line()
    link = GuestLink("hash", OM, thought.id, now() + timedelta(days=7))

    async def work(pool):
        links = PostgresGuestLinks(pool)
        await PostgresThoughts(pool).add(thought)
        await links.add(link)
        assert await links.find("hash") == link
        await links.revoke(RIYA, thought.id)
        assert (await links.find("hash")).revoked_at is None
        await links.revoke(OM, thought.id)
        assert (await links.find("hash")).revoked_at is not None
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            async with as_user(pool, OM) as db:
                await db.execute("select * from guest_links")

    with_pool(work)
