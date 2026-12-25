"""Asking your agent to remind you, and what is in your calendar."""

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta

import psycopg
import pytest

from app.calendar.events import CalendarEvent
from app.calendar.tokens import CalendarAccount, PostgresCalendarAccounts
from app.db.pool import make_pool
from app.features.moments.models import now
from app.features.reminders.mine import remind_due
from app.features.reminders.store import PostgresReminders, Reminder
from app.features.thoughts.queries import as_user

from ..conftest import OM, RIYA, TZ
from .conftest import cards


@pytest.fixture
def remind(plan):
    def _remind(client, words="Remind me to buy medicine", what="buy medicine", **filled):
        return plan(client, words, None, intent="remind", remind_of=what, **filled)["card"]

    return _remind


def make_due(context):
    for key, row in context.reminders.rows.items():
        context.reminders.rows[key] = replace(row, at=now() - timedelta(seconds=1))


def test_a_reminder_is_kept_and_turns_up_when_due(om, riya, remind, context):
    kept = remind(om, "Remind me in 10 minutes to buy medicine", in_minutes=10)
    assert (kept["kind"], kept["what"], kept["is_due"]) == ("reminder", "buy medicine", False)
    due_in = datetime.fromisoformat(kept["at"]) - now()
    assert timedelta(minutes=9) < due_in <= timedelta(minutes=10)
    assert asyncio.run(remind_due(context)) == []

    make_due(context)
    asyncio.run(remind_due(context))
    asyncio.run(remind_due(context))
    [_, due] = cards(om)
    assert due["is_due"] and due["state"] == "fired" and cards(riya) == []


def test_reminders_work_before_anyone_is_added(om, remind, circles):
    circles.clear()
    assert remind(om)["what"] == "buy medicine"


def test_a_reminder_without_a_time_can_get_one(om, remind, context):
    first = remind(om)
    assert first["at"] is None
    second = remind(om, "tomorrow at 6 pm", day="tomorrow", at="18:00", is_new_request=False)
    assert second["reminder_id"] == first["reminder_id"] and len(context.reminders.rows) == 1
    here = datetime.fromisoformat(second["at"]).astimezone(TZ)
    assert here.hour == 18 and here.date() == (now().astimezone(TZ) + timedelta(days=1)).date()


def test_a_second_reminder_never_replaces_the_first(om, remind, context):
    remind(om)
    # The AI wrongly takes it for a change to the first.
    remind(om, "Remind me to call Amma", what="call Amma", is_new_request=False)
    assert {r.what for r in context.reminders.rows.values()} == {"buy medicine", "call Amma"}


def test_words_the_ai_made_up_are_not_kept(om, remind):
    assert remind(om, "Yaad dilana, doctor", what="visit the dentist")["what"] == (
        "Yaad dilana, doctor"
    )


def test_a_time_that_has_passed_is_not_kept(om, remind, context):
    today = now().astimezone(TZ).date().isoformat()
    assert remind(om, date=today, at="00:00") == {"kind": "help", "why": "time_passed"}
    assert context.reminders.rows == {}


def test_the_list_shows_what_is_still_open(om, riya, remind, plan):
    ids = [
        remind(om, f"Remind me to {what}", what=what, in_minutes=minutes)["reminder_id"]
        for what, minutes in (("buy milk", None), ("call Amma", 60), ("pay rent", 5))
    ]
    listed = plan(om, "What are my reminders?", None, intent="see_reminders")["card"]
    assert [r["what"] for r in listed["reminders"]] == ["pay rent", "call Amma", "buy milk"]

    assert riya.post(f"/v1/reminders/{ids[0]}/done").status_code == 404
    assert riya.delete(f"/v1/reminders/{ids[0]}").status_code == 404
    for _ in range(2):
        assert om.post(f"/v1/reminders/{ids[0]}/done").status_code == 204
    assert om.delete(f"/v1/reminders/{ids[1]}").status_code == 204
    assert [r["what"] for r in om.get("/v1/reminders").json()] == ["pay rent"]
    # The earlier list in the chat is up to date too.
    assert len(cards(om)[-1]["reminders"]) == 1


class Calendar:
    def __init__(self, events=None, is_down=False):
        self.found, self.is_down, self.asked = events, is_down, []

    async def free(self, user_id, windows):
        if self.is_down:
            raise RuntimeError("down")
        return windows

    async def events(self, user_id, span):
        self.asked.append((user_id, span))
        if self.is_down:
            raise RuntimeError("down")
        return self.found


def test_the_agent_reads_your_calendar(om, plan, context):
    start = datetime(2027, 1, 3, 19, tzinfo=TZ)
    event = CalendarEvent(title="Dentist", start=start, end=start + timedelta(hours=1))
    context.calendars = Calendar([event])
    card = plan(om, "What's on tomorrow?", None, intent="see_calendar", day="tomorrow")["card"]
    assert card["state"] == "found" and card["events"][0]["title"] == "Dentist"
    [(who, span)] = context.calendars.asked
    assert who == OM and span.end - span.start == timedelta(days=1)


@pytest.mark.parametrize(
    ("calendar", "state"),
    [(Calendar(None), "not_connected"), (Calendar(is_down=True), "unavailable")],
)
def test_a_calendar_that_cannot_be_read_says_so(om, plan, context, calendar, state):
    context.calendars = calendar
    card = plan(om, "Am I free today?", None, intent="see_calendar", day="today")["card"]
    assert (card["state"], card["events"]) == (state, [])


def test_times_are_still_offered_when_the_calendar_is_down(om, plan, context):
    context.calendars = Calendar(is_down=True)
    assert plan(om)["card"]["kind"] == "plan"


def test_reminders_and_calendars_on_a_real_postgres(database_url):
    with psycopg.connect(database_url, autocommit=True) as db:
        db.execute("insert into auth.users values (%s), (%s)", (OM, RIYA))
    late = Reminder(owner_id=OM, what="pay rent", at=now() - timedelta(minutes=1))
    soon = Reminder(owner_id=OM, what="call Amma", at=now() + timedelta(hours=1))
    someday = Reminder(owner_id=OM, what="buy milk")

    async def work():
        async with make_pool(database_url) as pool:
            store = PostgresReminders(pool)
            for reminder in (someday, soon, late):
                await store.save(reminder)
            assert await store.open(OM) == [late, soon, someday]
            assert await store.open(RIYA) == [] and await store.get(RIYA, late.id) is None
            assert await store.due() == [late]
            await store.mark_fired(late.id)
            assert await store.due() == []
            assert (await store.get(OM, late.id)).state == "fired"

            await store.save(replace(someday, at=soon.at))
            assert (await store.get(OM, someday.id)).at == soon.at
            await store.save(replace(someday, owner_id=RIYA, what="stolen"))
            assert (await store.get(OM, someday.id)).what == "buy milk"
            assert not await store.set_state(RIYA, someday.id, "done")
            assert await store.set_state(OM, someday.id, "done")
            assert not await store.set_state(OM, someday.id, "cancelled")
            assert [r.id for r in await store.open(OM)] == [late.id, soon.id]

            accounts = PostgresCalendarAccounts(pool)
            assert await accounts.get(OM) is None
            for token in ("one", "two"):
                await accounts.save(CalendarAccount(OM, "om@example.com", token))
            assert (await accounts.get(OM)).refresh_token == "two"
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                async with as_user(pool, OM) as db:
                    await db.execute("select refresh_token from calendar_accounts")
            await accounts.remove(OM)
            assert await accounts.get(OM) is None

    asyncio.run(work())
