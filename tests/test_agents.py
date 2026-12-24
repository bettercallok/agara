"""Two app users. Every step crosses the A2A gateway as a signed JSON-RPC call."""

import uuid

import httpx
import pytest
from sqlalchemy import select, update

from agara import worker
from agara.agent.common import agent_of
from agara.agent.messages import CallAsk, CallConfirm, WindowIn
from agara.db import sessionmaker
from agara.gateway import client as a2a_client
from agara.gateway.client import Peer, Refused
from agara.models import Ask, InboundAsk, Media, now
from agara.security import issue_jwt
from conftest import add_call, at, browser, connect_calendar, same_time, user_named, window

HOURS_8PM = [{"weekday": d, "start_minute": 1200, "end_minute": 1320} for d in range(7)]


async def send(client, person, **kw):
    r = await client.post("/api/asks", json={"person_id": person, **kw})
    assert r.status_code == 201, r.text
    return r.json()


async def inbox(client):
    return (await client.get("/api/home")).json()["waiting_for_you"]


async def agents() -> tuple[uuid.UUID, uuid.UUID]:
    async with sessionmaker()() as db:
        ids = [(await agent_of(db, (await user_named(db, n)).id)).id for n in ("Aarav", "Maa")]
    return ids[0], ids[1]


async def test_yes_books_both_sides(aarav, maa, connected):
    a = await send(aarav, connected, windows=[window(1, 19, 21)], message="Thursday after dinner?")
    assert a["state"] == "waiting" and a["channel"] == "agent" and a["share"] is None
    [got] = await inbox(maa)
    assert got["from_name"] == "Aarav" and got["message"] == "Thursday after dinner?"
    r = await maa.post(f"/api/inbox/{got['id']}/accept", json={"start": got["options"][0]})
    assert r.json() == {"booked": True}
    for client in (aarav, maa):
        home = (await client.get("/api/home")).json()
        assert same_time(home["upcoming"][0]["starts_at"], at(1, 19)) and home["waiting_for_you"] == []
    async with sessionmaker()() as db:
        assert (await db.scalars(select(InboundAsk.state))).all() == ["completed"]


async def test_only_times_that_suit_her_are_offered(aarav, maa, connected):
    await maa.put("/api/me/call-hours", json=HOURS_8PM)
    await send(aarav, connected, windows=[window(1, 19, 21), window(2, 10, 12)])
    [got] = await inbox(maa)
    assert all(same_time(o, at(1, 20)) for o in got["options"])


async def test_no_match_asks_the_asker_before_her(aarav, maa, connected):
    await maa.put("/api/me/call-hours", json=HOURS_8PM)
    a = await send(aarav, connected, windows=[window(1, 10, 12)])
    assert a["state"] == "needs_you" and a["proposal"]["by_person"] is False
    assert await inbox(maa) == []
    assert (await maa.get("/api/notifications")).json() == []
    start = next(s for s in a["proposal"]["starts"] if same_time(s, at(1, 20)))
    a = (await aarav.post(f"/api/asks/{a['id']}/approve", json={"start": start})).json()
    assert a["state"] == "waiting"
    [got] = await inbox(maa)
    assert len(got["options"]) == 1 and same_time(got["options"][0], at(1, 20))


async def test_she_suggests_another_time(aarav, maa, connected):
    a = await send(aarav, connected, windows=[window(1, 19, 21)])
    [got] = await inbox(maa)
    r = await maa.post(
        f"/api/inbox/{got['id']}/suggest",
        json={"windows": [window(3, 11, 12)], "words": "Sunday 11 is better"},
    )
    assert r.status_code == 204, r.text
    a = (await aarav.get(f"/api/asks/{a['id']}")).json()
    assert a["state"] == "needs_you" and a["reply_text"] == "Sunday 11 is better"
    assert await inbox(maa) == []
    a = (await aarav.post(f"/api/asks/{a['id']}/approve", json={"start": a["proposal"]["starts"][0]})).json()
    assert a["state"] == "booked"
    assert same_time((await maa.get("/api/home")).json()["upcoming"][0]["starts_at"], at(3, 11))


async def test_decline_carries_no_reason(aarav, maa, connected):
    a = await send(aarav, connected, windows=[window(1, 19, 21)])
    [got] = await inbox(maa)
    await maa.post(f"/api/inbox/{got['id']}/decline")
    a = (await aarav.get(f"/api/asks/{a['id']}")).json()
    assert a["state"] == "declined" and a["reply_text"] is None


async def test_slot_taken_meanwhile_is_offered_again(aarav, maa, connected):
    await send(aarav, connected, windows=[window(1, 19, 21)])
    [got] = await inbox(maa)
    await add_call("Aarav", connected, at(1, 19))
    r = await maa.post(f"/api/inbox/{got['id']}/accept", json={"start": got["options"][0]})
    assert r.json() == {"booked": False}
    [again] = await inbox(maa)
    assert again["id"] == got["id"] and same_time(again["options"][0], at(1, 19, 30))


async def test_withdrawn_ask_leaves_her_inbox(aarav, maa, connected):
    a = await send(aarav, connected, windows=[window(1, 19, 21)])
    await aarav.post(f"/api/asks/{a['id']}/cancel")
    assert await inbox(maa) == []


async def test_lost_push_is_recovered_by_the_worker(aarav, maa, connected, monkeypatch):
    a = await send(aarav, connected, windows=[window(1, 19, 21)])
    [got] = await inbox(maa)
    online = a2a_client.http_client_factory

    def offline(**kw):
        def refuse(_):
            raise httpx.ConnectError("offline")

        return httpx.AsyncClient(transport=httpx.MockTransport(refuse), **kw)

    monkeypatch.setattr(a2a_client, "http_client_factory", offline)
    r = await maa.post(f"/api/inbox/{got['id']}/accept", json={"start": got["options"][0]})
    assert r.json() == {"booked": False}
    monkeypatch.setattr(a2a_client, "http_client_factory", online)
    async with sessionmaker()() as db:
        await db.execute(update(Ask).values(synced_at=now() - worker.timedelta(minutes=5)))
        await db.commit()
    await worker.run_once()
    assert (await aarav.get(f"/api/asks/{a['id']}")).json()["state"] == "booked"
    assert len((await maa.get("/api/home")).json()["upcoming"]) == 1


async def test_her_agent_being_down_delays_the_ask(aarav, maa, connected, monkeypatch):
    online = a2a_client.http_client_factory
    monkeypatch.setattr(
        a2a_client,
        "http_client_factory",
        lambda **kw: httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(503)), **kw),
    )
    assert (await send(aarav, connected, windows=[window(1, 19, 21)]))["state"] == "waiting"
    monkeypatch.setattr(a2a_client, "http_client_factory", online)
    async with sessionmaker()() as db:
        await db.execute(update(Ask).values(synced_at=now() - worker.timedelta(minutes=5)))
        await db.commit()
    await worker.run_once()
    assert len(await inbox(maa)) == 1


async def test_muting_is_invisible_to_the_sender(aarav, maa, connected):
    [person] = (await maa.get("/api/home")).json()["people"]
    await maa.patch(f"/api/people/{person['id']}", json={"muted": True})
    assert (await send(aarav, connected, windows=[window(1, 19, 21)]))["state"] == "waiting"
    assert await inbox(maa) == [] and (await maa.get("/api/notifications")).json() == []


async def test_withdrawn_permission_stops_asks(aarav, maa, connected):
    [person] = (await maa.get("/api/home")).json()["people"]
    await maa.delete(f"/api/people/{person['id']}/connection")
    assert (await send(aarav, connected, windows=[window(1, 19, 21)]))["state"] == "failed"
    assert await inbox(maa) == []


async def test_voice_note_travels_with_the_ask(aarav, maa, connected):
    voice = b"\x1aE\xdf\xa3" + b"\x00" * 500
    up = await aarav.post(
        "/api/media/voice", content=voice, headers={"Content-Type": "audio/webm;codecs=opus"}
    )
    await send(aarav, connected, windows=[window(1, 19, 21)], voice_id=up.json()["id"])
    [got] = await inbox(maa)
    r = await maa.get(f"/api/media/{got['voice_id']}")
    assert r.content == voice and r.headers["content-type"] == "audio/webm"
    assert (await maa.get(f"/api/media/{up.json()['id']}")).status_code == 404  # not the original
    async with sessionmaker()() as db:
        assert len((await db.scalars(select(Media.id))).all()) == 2


async def test_both_calendars_are_respected(aarav, maa, connected, google):
    await connect_calendar("Maa")
    google.busy = [(at(1, 19), at(1, 20, 30))]
    await send(aarav, connected, windows=[window(1, 19, 21)])
    [got] = await inbox(maa)
    assert same_time(got["options"][0], at(1, 20, 30))


# What a hostile agent could try


async def test_the_card_is_hidden_from_strangers(aarav, maa, connected):
    a, m = await agents()
    url = f"/a2a/{m}/.well-known/agent-card.json"
    async with browser() as stranger:
        assert (await stranger.get(url)).status_code == 404
        assert (await stranger.get(url + "?invite=guess")).status_code == 404
        r = await stranger.get(url, headers={"Authorization": f"Bearer {issue_jwt('a2a', str(a), str(m))}"})
    assert r.status_code == 200 and "98765" not in r.text and "example.com" not in r.text


async def test_tokens_only_work_for_the_agent_they_name(aarav, maa, connected):
    a, m = await agents()
    async with browser() as c:
        for token in ("junk", issue_jwt("a2a", str(a), str(a)), issue_jwt("mcp", str(a), str(m))):
            r = await c.post(f"/a2a/{m}", json={}, headers={"Authorization": f"Bearer {token}"})
            assert r.status_code == 401 or "error" in r.json()
        body = {"jsonrpc": "2.0", "id": 1, "method": "GetTask", "params": {"id": str(uuid.uuid4())}}
        r = await c.post(f"/a2a/{m}", json=body, headers={"Authorization": "Bearer junk"})
        assert r.status_code == 401


async def test_an_agent_cannot_book_a_time_nobody_agreed_to(aarav, maa, connected):
    a = await send(aarav, connected, windows=[window(1, 19, 21)])
    me, other = await agents()
    async with sessionmaker()() as db:
        task_id = (await db.get(Ask, uuid.UUID(a["id"]))).task_id
    with pytest.raises(Refused):
        await Peer(me, other).send(
            CallConfirm(start=at(1, 19), method="phone"),
            message_id="m",
            ask_id=uuid.UUID(a["id"]),
            task_id=task_id,
        )
    assert (await maa.get("/api/home")).json()["upcoming"] == []


async def test_a_third_agent_cannot_see_the_task(aarav, maa, connected):
    from conftest import signed_up

    a = await send(aarav, connected, windows=[window(1, 19, 21)])
    async with await signed_up("Mallory"):
        pass
    _, m = await agents()
    async with sessionmaker()() as db:
        mallory = (await agent_of(db, (await user_named(db, "Mallory")).id)).id
        task_id = (await db.get(Ask, uuid.UUID(a["id"]))).task_id
    async with browser() as c:
        for method, params in (("GetTask", {"id": task_id}), ("CancelTask", {"id": task_id})):
            r = await c.post(
                f"/a2a/{m}",
                json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                headers={
                    "Authorization": f"Bearer {issue_jwt('a2a', str(mallory), str(m))}",
                    "A2A-Version": "1.0",
                },
            )
            assert r.json()["error"]["message"] == "Task not found"


async def test_one_open_ask_per_sender(aarav, maa, connected):
    await send(aarav, connected, windows=[window(1, 19, 21)])
    r = await aarav.post("/api/asks", json={"person_id": connected, "windows": [window(2, 19, 21)]})
    assert r.status_code == 409
    me, other = await agents()
    payload = CallAsk(minutes=20, expires=at(1, 21), windows=[WindowIn(**window(2, 19, 21))])
    with pytest.raises(Refused):
        await Peer(me, other).send(payload, message_id="second", ask_id=uuid.uuid4())


async def test_a_retry_does_not_ask_twice(aarav, maa, connected):
    a = await send(aarav, connected, windows=[window(1, 19, 21)])
    me, other = await agents()
    payload = CallAsk(minutes=20, expires=at(1, 21), windows=[WindowIn(**window(1, 19, 21))])
    task = await Peer(me, other).send(payload, message_id=a["id"], ask_id=uuid.UUID(a["id"]))
    [got] = await inbox(maa)
    assert got["id"] == task.id


async def test_fake_callbacks_are_ignored(aarav, connected):
    a = await send(aarav, connected, windows=[window(1, 19, 21)])
    async with browser() as c:
        r = await c.post(f"/a2a/callbacks/{a['id']}", headers={"X-A2A-Notification-Token": "x"}, json={})
    assert r.status_code == 404


async def test_handle_lookup_is_for_approved_contacts_only(aarav, maa, connected):
    handle = (await maa.get("/api/me")).json()["handle"]
    assert (await aarav.get(f"/api/atlas/agents/{handle}")).status_code == 404  # private by default
    await maa.patch("/api/me", json={"visibility": "contacts"})
    assert (await aarav.get(f"/api/atlas/agents/{handle}")).json()["name"] == "Maa"
    from conftest import signed_up

    async with await signed_up("Mallory") as mallory:
        assert (await mallory.get(f"/api/atlas/agents/{handle}")).status_code == 404
