"""Asking someone who does not have the app, through a WhatsApp link."""

import asyncio

from agara.agent import ai
from conftest import add_call, at, browser, connect_calendar, same_time, window


async def ask(client, windows=None, **kw):
    person = (
        await client.post(
            "/api/people",
            json={"name": "Maa", "phone": "+919876543210", "call_method": kw.pop("way", "phone")},
        )
    ).json()
    body = {"person_id": person["id"], **({"windows": windows} if windows else {}), **kw}
    r = await client.post("/api/asks", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def token(a) -> str:
    return a["share"]["url"].rsplit("/", 1)[1]


async def test_maa_taps_a_time(aarav):
    a = await ask(aarav, [window(1, 19, 21)], message="Maa, bahut din ho gaye!")
    assert a["share"]["whatsapp_url"].startswith("https://wa.me/919876543210?text=Maa")

    async with browser() as phone:
        page = (await phone.get(f"/api/r/{token(a)}")).json()
        assert page["from_name"] == "Aarav" and page["message"] == "Maa, bahut din ho gaye!"
        assert 1 <= len(page["options"]) <= 3 and same_time(page["options"][0], at(1, 19))
        r = await phone.post(f"/api/r/{token(a)}/accept", json={"start": page["options"][0]})
        assert r.json() == {"booked": True}
        assert (await phone.get(f"/api/r/{token(a)}")).json()["state"] == "booked"

    home = (await aarav.get("/api/home")).json()
    assert home["upcoming"][0]["start_url"] == "tel:+919876543210"
    assert home["people"][0]["open_ask"] is None


async def test_two_taps_book_one_call(aarav):
    a = await ask(aarav, [window(1, 19, 21)])
    async with browser() as phone:
        options = (await phone.get(f"/api/r/{token(a)}")).json()["options"]
        results = await asyncio.gather(
            *(phone.post(f"/api/r/{token(a)}/accept", json={"start": o}) for o in options)
        )
    assert sorted(r.status_code for r in results) == [200] + [409] * (len(options) - 1)
    assert len((await aarav.get("/api/home")).json()["upcoming"]) == 1


async def test_only_offered_times_can_be_accepted(aarav):
    a = await ask(aarav, [window(1, 19, 21)])
    async with browser() as phone:
        r = await phone.post(f"/api/r/{token(a)}/accept", json={"start": at(1, 3).isoformat()})
    assert r.status_code == 409


async def test_time_taken_meanwhile_gives_the_next_one(aarav):
    a = await ask(aarav, [window(1, 19, 21)])
    await add_call("Aarav", a["person_id"], at(1, 19))
    async with browser() as phone:
        r = await phone.post(f"/api/r/{token(a)}/accept", json={"start": at(1, 19).isoformat()})
        assert r.json() == {"booked": False}
        assert same_time((await phone.get(f"/api/r/{token(a)}")).json()["options"][0], at(1, 19, 30))


async def test_the_middle_of_the_night_goes_back_to_the_asker_first(aarav):
    a = await ask(aarav, [window(2, 2, 4)])
    assert a["state"] == "needs_you" and a["proposal"]["by_person"] is False and a["share"] is None
    start = a["proposal"]["starts"][0]
    a = (await aarav.post(f"/api/asks/{a['id']}/approve", json={"start": start})).json()
    async with browser() as phone:
        page = (await phone.get(f"/api/r/{token(a)}")).json()
    assert page["state"] == "open" and len(page["options"]) == 1


async def test_her_own_words(aarav, monkeypatch):
    """ "Sunday 11 is better": read, confirmed by her, then approved by Aarav."""

    async def fake(text, options, tz, now):
        day = at(3, 0).date()
        return ai.ReplyReading(
            intent="suggest", option=None, windows=[ai.LocalWindow(day=day, start="11:00", end="12:00")]
        )

    monkeypatch.setattr(ai, "read_reply", fake)
    a = await ask(aarav, [window(1, 19, 21)])
    async with browser() as phone:
        url = f"/api/r/{token(a)}"
        read = (await phone.post(f"{url}/reply", json={"text": "Sunday 11 is better"})).json()
        assert read["intent"] == "suggest" and same_time(read["windows"][0]["start"], at(3, 11))
        # Reading alone changes nothing.
        assert (await phone.get(url)).json()["state"] == "open"
        r = await phone.post(
            f"{url}/suggest", json={"windows": read["windows"], "words": "Sunday 11 is better"}
        )
        assert r.status_code == 204
        assert (await phone.get(url)).json()["state"] == "sent"

    mine = (await aarav.get(f"/api/asks/{a['id']}")).json()
    assert mine["state"] == "needs_you" and mine["reply_text"] == "Sunday 11 is better"
    r = await aarav.post(f"/api/asks/{a['id']}/approve", json={"start": mine["proposal"]["starts"][0]})
    assert r.json()["state"] == "booked" and same_time(r.json()["chosen_start"], at(3, 11))


async def test_without_ai_her_words_still_reach_the_asker(aarav):
    a = await ask(aarav, [window(1, 19, 21)])
    async with browser() as phone:
        url = f"/api/r/{token(a)}"
        assert (await phone.post(f"{url}/reply", json={"text": "kal baat karte hain"})).json()[
            "intent"
        ] == "unclear"
        await phone.post(f"{url}/suggest", json={"words": "kal baat karte hain"})
    assert (await aarav.get(f"/api/asks/{a['id']}")).json()["reply_text"] == "kal baat karte hain"


async def test_decline_gives_no_reason_and_closes_the_link(aarav):
    a = await ask(aarav, [window(1, 19, 21)], message="secret words")
    async with browser() as phone:
        assert (await phone.post(f"/api/r/{token(a)}/decline")).status_code == 204
        page = (await phone.get(f"/api/r/{token(a)}")).json()
    assert page["state"] == "closed" and page["message"] == ""
    texts = [n["text"] for n in (await aarav.get("/api/notifications")).json()]
    assert texts == ["The call with Maa didn't work out this time."]


async def test_forged_links_do_not_work(aarav):
    good = token(await ask(aarav, [window(1, 19, 21)]))
    bad = ("A" if good[-6] != "A" else "B").join([good[:-6], good[-5:]])
    async with browser() as phone:
        for t in (bad, "x", "é", good[:20]):
            assert (await phone.get(f"/api/r/{t}")).status_code == 404


async def test_meet_link_and_busy_times_come_through_mcp(aarav, google):
    await connect_calendar("Aarav")
    google.busy = [(at(1, 19), at(1, 20))]
    a = await ask(aarav, [window(1, 19, 21)], way="meet")
    async with browser() as phone:
        url = f"/api/r/{token(a)}"
        options = (await phone.get(url)).json()["options"]
        assert same_time(options[0], at(1, 20))
        await phone.post(f"{url}/accept", json={"start": options[0]})
        assert (await phone.get(url)).json()["join_url"] == "https://meet.google.com/abc-defg-hij"
    # We never even ask Google for the user's events.
    assert not any(method == "GET" for method, _ in google.requests)


async def test_lost_google_access_falls_back_to_call_hours(aarav, google):
    await connect_calendar("Aarav")
    google.revoked = True
    a = await ask(aarav, [window(1, 19, 21)], way="meet")
    async with browser() as phone:
        url = f"/api/r/{token(a)}"
        await phone.post(f"{url}/accept", json={"start": (await phone.get(url)).json()["options"][0]})
        assert (await phone.get(url)).json()["method"] == "phone"
    assert (await aarav.get("/api/me")).json()["calendar"] == "needs_reconnect"
