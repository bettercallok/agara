"""The chat and moments on a real Postgres. See `database_url` in tests/conftest.py."""

import asyncio
from dataclasses import replace
from datetime import timedelta

import psycopg
import pytest

from app.agent.times import When
from app.agent.understand import Request
from app.db.pool import make_pool
from app.features.chat.models import ChatMessage, MomentCard, PlanCard
from app.features.chat.queries import PostgresChat
from app.features.moments.allowed import PostgresAllowed
from app.features.moments.models import Moment, Window, expiry_of, now
from app.features.moments.queries import PostgresMoments
from app.features.thoughts.queries import as_user

from ..conftest import DADI, OM, RIYA

STRANGER = DADI.id


@pytest.fixture
def with_pool(database_url):
    with psycopg.connect(database_url, autocommit=True) as db:
        db.execute("insert into auth.users values (%s), (%s), (%s)", (OM, RIYA, STRANGER))

    def run(work):
        async def go():
            async with make_pool(database_url) as pool:
                await work(pool)

        asyncio.run(go())

    return run


def moment(**fields) -> Moment:
    options = [now() + timedelta(days=day) for day in (1, 2)]
    row = Moment(
        asker_id=OM,
        person_id=DADI.id,
        other_id=RIYA,
        minutes=20,
        way="meet",
        windows=[Window(options[0], options[1])],
        options=options,
        expires_at=expiry_of(options),
    )
    return replace(row, **fields)


def test_a_moment_round_trips_and_is_settled_once(with_pool):
    asked, declined = moment(), moment()

    async def work(pool):
        store = PostgresMoments(pool)
        assert await store.add(asked) is True and await store.add(asked) is False
        assert await store.get(asked.id) == asked
        assert await store.set_join_url(asked.id, "https://x") is None

        # Two phones answer in the same second.
        answers = await asyncio.gather(*(store.agree(asked.id, start) for start in asked.options))
        [agreed] = [answer for answer in answers if answer]
        for user_id, count in ((OM, 1), (RIYA, 1), (STRANGER, 0)):
            assert len(await store.agreed(user_id)) == count
        assert (await store.get(asked.id)).chosen_start == agreed.chosen_start
        assert await store.close(asked.id) is None
        assert (await store.set_join_url(asked.id, "https://x")).join_url == "https://x"

        await store.add(declined)
        assert (await store.close(declined.id)).state == "closed"
        assert await store.agree(declined.id, declined.options[0]) is None

    with_pool(work)


def test_a_new_round_replaces_the_times_once(with_pool):
    asked = moment()

    async def work(pool):
        store = PostgresMoments(pool)
        await store.add(asked)
        later = [start + timedelta(days=7) for start in asked.options]
        new = replace(
            asked,
            options=later,
            refused=asked.options,
            windows=[Window(later[0], later[1])],
            expires_at=expiry_of(later),
        )
        # Two phones say "none of these" in the same second.
        rounds = await asyncio.gather(store.next_round(new), store.next_round(new))
        [saved] = [row for row in rounds if row]
        assert (saved.round, saved.options, saved.refused) == (2, later, asked.options)
        assert saved.windows == new.windows and await store.get(asked.id) == saved

        # A time that was turned down can no longer be agreed.
        assert await store.agree(asked.id, asked.options[0]) is None
        assert (await store.agree(asked.id, later[0])).state == "agreed"
        assert await store.next_round(replace(new, round=2)) is None

        # Moving it gives up the agreed time, but only the one that was seen.
        assert await store.next_round(replace(new, round=2), gives_up=later[1]) is None
        moved = await store.next_round(replace(new, round=2), gives_up=later[0])
        assert (moved.state, moved.round, moved.chosen_start) == ("asking", 3, None)
        assert moved.moved_from == later[0] and moved.join_url is None

        await store.agree(asked.id, later[1])
        stopped = await store.withdraw(asked.id)
        assert (stopped.state, stopped.chosen_start) == ("withdrawn", None)
        assert stopped.moved_from == later[1]
        assert await store.withdraw(asked.id) is None

    with_pool(work)


def test_only_the_server_lets_an_agent_agree(with_pool):
    async def work(pool):
        allowed = PostgresAllowed(pool)
        await allowed.add(RIYA, OM)
        await allowed.add(RIYA, OM)
        assert await allowed.has(RIYA, OM) and not await allowed.has(OM, RIYA)
        for user_id, count in ((RIYA, 1), (OM, 0)):
            async with as_user(pool, user_id) as db:
                rows = await (await db.execute("select * from agent_allowed")).fetchall()
                assert len(rows) == count
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            async with as_user(pool, OM) as db:
                await db.execute("insert into agent_allowed values (%s, %s)", (RIYA, OM))
        await allowed.remove(RIYA, OM)
        assert not await allowed.has(RIYA, OM)

    with_pool(work)


def test_only_the_two_people_can_read_a_moment_and_neither_can_change_it(with_pool):
    asked = moment()

    async def work(pool):
        await PostgresMoments(pool).add(asked)
        for user_id, count in ((OM, 1), (RIYA, 1), (STRANGER, 0)):
            async with as_user(pool, user_id) as db:
                rows = await (await db.execute("select id from moments")).fetchall()
                assert len(rows) == count
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            async with as_user(pool, RIYA) as db:
                await db.execute("update moments set state = 'closed'")

    with_pool(work)


def test_the_chat_round_trips_and_belongs_to_one_person(with_pool):
    plan = PlanCard(
        request=Request(person_id=DADI.id, when=When("sunday", part="evening")), options=[now()]
    )
    mine = ChatMessage(owner_id=OM, author="me", voice_path="a.webm", duration_ms=900)
    answer = ChatMessage(owner_id=OM, author="agent", card=plan)

    async def work(pool):
        chat = PostgresChat(pool)
        assert await chat.add(mine) is True and await chat.add(mine) is False
        await chat.add(answer)
        assert await chat.latest(OM) == [mine, answer]
        assert await chat.latest(OM, since=mine.created_at) == [answer]
        assert await chat.latest(RIYA) == [] and await chat.get(RIYA, mine.id) is None

        await chat.set_words(OM, mine.id, "hello")
        assert (await chat.get(OM, mine.id)).words == "hello"
        done = MomentCard(moment_id=mine.id)
        await chat.set_card(RIYA, answer.id, done)
        assert (await chat.get(OM, answer.id)).card == plan
        await chat.set_card(OM, answer.id, done)
        assert (await chat.get(OM, answer.id)).card == done

        # A forged card could open someone else's voice note, so nobody writes their own.
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            async with as_user(pool, OM) as db:
                await db.execute("update chat_messages set card = null")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            async with as_user(pool, OM) as db:
                await db.execute("select * from ai_spend")

    with_pool(work)
