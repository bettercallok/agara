"""Tests run against a real Postgres, and the agents talk real A2A and MCP to each other in-process."""

import asyncio
import os
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://agara:agara@localhost:55432/agara_test")
os.environ["SECRET_KEY"] = "test-secret-test-secret-test-secret"
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["GOOGLE_CLIENT_ID"] = "test-client"
os.environ["GOOGLE_CLIENT_SECRET"] = "test-secret"
os.environ["PUBLIC_BASE_URL"] = "http://localhost:8000"
os.environ["A2A_BASE_URL"] = "http://atlas.test"
os.environ["CALENDAR_MCP_URL"] = "http://calendar.test/mcp"
os.environ["MAX_ASKS_PER_DAY"] = "50"

import httpx  # noqa: E402
import httpx2  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402

from agara import ratelimit  # noqa: E402
from agara.cal import client as calendar_client  # noqa: E402
from agara.cal import server as calendar_server  # noqa: E402
from agara.cal.google import Google  # noqa: E402
from agara.db import sessionmaker  # noqa: E402
from agara.gateway import client as a2a_client  # noqa: E402
from agara.main import app  # noqa: E402
from agara.models import Base, CalendarAccount, Call, User  # noqa: E402
from agara.security import encrypt  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")


class FakeGoogle:
    """Answers like Google's API and remembers what it was asked."""

    def __init__(self) -> None:
        self.busy: list[tuple[datetime, datetime]] = []
        self.events: dict[str, dict] = {}
        self.requests: list[tuple[str, str]] = []
        self.revoked = False

    def handle(self, r: httpx.Request) -> httpx.Response:
        path = r.url.path
        self.requests.append((r.method, path))
        if path == "/token":
            if self.revoked:
                return httpx.Response(400, json={"error": "invalid_grant"})
            return httpx.Response(200, json={"access_token": "at"})
        if path.endswith("/freeBusy"):
            busy = [{"start": a.isoformat(), "end": b.isoformat()} for a, b in self.busy]
            return httpx.Response(200, json={"calendars": {"primary": {"busy": busy}}})
        if path.endswith("/calendars"):
            return httpx.Response(200, json={"id": "calls-calendar"})
        if r.method == "DELETE":
            self.events.pop(path.rsplit("/", 1)[1])
            return httpx.Response(204)
        if path.endswith("/events"):
            id_ = f"ev{len(self.events)}"
            self.events[id_] = {"id": id_, "hangoutLink": "https://meet.google.com/abc-defg-hij"}
            return httpx.Response(200, json=self.events[id_])
        raise AssertionError(path)


@pytest.fixture(autouse=True)
async def clean():
    ratelimit._hits.clear()
    async with sessionmaker()() as db:
        await db.execute(text(f"truncate {', '.join(t.name for t in Base.metadata.sorted_tables)} cascade"))
        await db.commit()


@pytest.fixture
async def google(monkeypatch):
    fake = FakeGoogle()
    mcp_app = calendar_server.app(Google(httpx.MockTransport(fake.handle)))
    monkeypatch.setattr(
        calendar_client,
        "http_client_factory",
        lambda **kw: httpx2.AsyncClient(transport=httpx2.ASGITransport(mcp_app), **kw),
    )
    # The server's lifespan has to start and stop in one task, which pytest fixtures do not promise.
    ready, done = asyncio.Event(), asyncio.Event()

    async def serve():
        async with mcp_app.router.lifespan_context(mcp_app):
            ready.set()
            await done.wait()

    task = asyncio.create_task(serve())
    await ready.wait()
    yield fake
    done.set()
    await task


@pytest.fixture(autouse=True)
def agents_online(monkeypatch):
    """Route A2A traffic to the app itself."""
    monkeypatch.setattr(
        a2a_client,
        "http_client_factory",
        lambda **kw: httpx.AsyncClient(transport=httpx.ASGITransport(app), **kw),
    )


def browser(token: str | None = None) -> httpx.AsyncClient:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app), base_url="http://localhost:8000", headers=headers
    )


async def signed_up(name: str) -> httpx.AsyncClient:
    r = await browser().post(
        "/api/auth/signup", json={"email": f"{name}@example.com", "password": "long enough pw", "name": name}
    )
    assert r.status_code == 201, r.text
    return browser(r.json()["token"])


@pytest.fixture
async def aarav():
    async with await signed_up("Aarav") as c:
        yield c


@pytest.fixture
async def maa():
    async with await signed_up("Maa") as c:
        yield c


@pytest.fixture
async def connected(aarav, maa):
    """Aarav and Maa on each other's list with agents connected. Returns Aarav's entry for Maa."""
    person = (await aarav.post("/api/people", json={"name": "Maa", "phone": "+91 98765 43210"})).json()
    link = (await aarav.post(f"/api/people/{person['id']}/invite")).json()["url"]
    r = await maa.post(f"/api/invites/{link.rsplit('/', 1)[1]}/accept")
    assert r.status_code == 201, r.text
    return person["id"]


def at(days: int, hour: int, minute: int = 0) -> datetime:
    """A time on a coming day in India."""
    day = datetime.now(IST).date() + timedelta(days=days)
    return datetime.combine(day, time(hour, minute), IST)


def window(days: int, start: int, end: int) -> dict[str, str]:
    return {"start": at(days, start).isoformat(), "end": at(days, end).isoformat()}


def same_time(a: str, b: datetime) -> bool:
    return datetime.fromisoformat(a) == b


async def user_named(db, name: str) -> User:
    from sqlalchemy import select

    return (await db.scalars(select(User).where(User.name == name))).one()


async def connect_calendar(name: str) -> None:
    async with sessionmaker()() as db:
        user = await user_named(db, name)
        db.add(CalendarAccount(user_id=user.id, refresh_token_enc=encrypt("rt")))
        await db.commit()


async def add_call(name: str, person_id: str, start: datetime, minutes: int = 30) -> None:
    async with sessionmaker()() as db:
        user = await user_named(db, name)
        db.add(
            Call(
                owner_id=user.id,
                person_id=person_id,
                starts_at=start.astimezone(UTC),
                minutes=minutes,
                method="phone",
            )
        )
        await db.commit()
