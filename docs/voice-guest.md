# The chat, voice and the guest page

Om's half. You tell your agent who you want to talk to, typed or spoken. It asks them, and both of you end up with one time. Someone with no app hears your question in their own language on a web page, and taps a time.

```
record ─► POST /v1/thoughts ─► saved, answered at once
                 └─ background: Saaras (words) ─► Mayura (translate) ─► Bulbul (read aloud)
share  ─► POST /v1/thoughts/{id}/link ─► WhatsApp ─► /g/{token} ─► guest replies ─► same pipeline back

chat   ─► POST /v1/chat/messages ─► Saaras (if spoken) ─► Sarvam-105B fills in a form ─► code works out times
                 └─ a plan card ─► yes ─► a "moment" with up to three times
                                            ├─ has the app: a card in their chat ─► tap a time
                                            ├─ WhatsApp only: /g/{token} ─► tap a time
                                            └─ neither: a card for you, with a good time to call
```

- **The real voice never waits for AI.** If Sarvam is down, the link still opens and the voice still plays. In the chat, people tap a name instead.
- **The AI only fills in a form.** Code checks every field, compares the times and asks who is meant when it isn't sure (`app/agent`).
- **Nothing is sent before a yes.** The card shows the exact words, or the voice note and what is said in it.
- **What was said for one person never goes to another**, even if the AI takes a new request for a change to the last one.

## Run it

```bash
cp .env.example .env          # add SARVAM_API_KEY; keep APP_ENV=development
cd frontend && npm install && npm run build
cd ../backend && uv sync
uv run python -m app.voice.check_sarvam                      # one real call to each voice model
uv run python -m app.agent.check_phrases                     # about 100 sentences, 4 minutes and a few rupees. Add follow_up to run only those
uv run uvicorn app.voice.dev:app
```

- <http://localhost:8000/chat.html> is Om's chat, and <http://localhost:8000/chat.html?as=riya> is Riya's. Open both side by side. Add `&lang=hi` (or `?lang=hi`) for Hindi.
- <http://localhost:8000/record.html> records a thought without the chat.

### Keep thoughts after a restart

Without `DATABASE_URL` the demo keeps everything in memory. With Docker running, this gives it a real Postgres:

```bash
docker compose up -d --wait db                               # from the repo's top folder
# in .env: DATABASE_URL=postgresql://postgres:local@localhost:54329/agara
cd backend && uv run python -m app.db.migrate                # again whenever a migration is added
```

`docker compose down` stops it and keeps the data. Adding `-v` deletes the data. Voice files stay in `backend/.local/files`.

`DEMO_DATA=true` starts the demo with a few thoughts. With a Sarvam key, that makes paid calls once with a database, and at every start without one.

While editing the frontend, also run `npm run dev` and open <http://localhost:5173/record.html>. Phones only allow the microphone on `https`, so test on the deployed link.

Tests: `uv run pytest` in `backend`, `npm test` in `frontend`. The database tests are skipped unless you give them a database to wipe:

```bash
docker compose up -d --wait test-db
TEST_DATABASE_URL=postgresql://postgres:local@localhost:55432/agara_test uv run pytest
```

## Plugging it in

### Akshat: app, login and home screen

One call adds every route. Until `current_user` is passed, everyone is refused.

```python
context = build_context(get_voice_settings(), directory=directory, pool=pool)
context.calendars = calendars              # from Gauravi
context.on_ask.append(their_agent)         # from Vaishnavi
install_voice(app, context, current_user=current_user)   # current_user returns the user's UUID
```

- **Home screen:** `<ChatScreen />` from `features/chat` is the whole chat. It needs no props. Put everyone's cards around it, and wrap the app in `<WordsProvider value={wordsFor(language)}>` for Hindi.
- **Login:** call `setSignedInHeaders` from `voice/http.ts` once with the login header.
- **Database:** `make_pool(url)` in `app/db/pool.py` gives the pool; open it in the app's `lifespan`, as `app/voice/dev.py` does. `python -m app.db.migrate` runs every file in `db/migrations` once, in number order. It is written for Supabase too, but not tried there yet. Use Supabase's direct or session connection. `0001` and `0005` name the foreign keys to add once `people` exists.
- **Other screens:** `/thought/new` can show `<RecordScreen person={...} myName={...} />`. The guest page is its own entry, `guest.html`.
- **Deploy:** serve `frontend/dist` from the same host, and set `PUBLIC_URL` to the public `https` address. Set Sarvam's data retention to 0 days in its dashboard before anyone real records.

### Vaishnavi: people, and the other person's agent

`directory` is a small class with `person`, `people` and `profile` (see `Directory` in `app/voice/context.py`). What each field changes:

| Field | What it does |
|---|---|
| `Person.user_id` | Set once both have agreed to be linked. Requests then go to their own chat, and not by WhatsApp |
| `Person.has_whatsapp` | False for a basic phone. The agent then suggests a time to call them |
| `Person.whatsapp_phone` | "Send on WhatsApp" opens on their chat, so there is nobody to pick |
| `Person.phone`, `Profile.phone` | The number to call. The user's own one is shown to a guest only if they tick it |
| `time_zone` on both | Nobody is offered a call at 3 in the morning |
| `gender` on both, optional | Hindi verbs change with the speaker, and Mayura picks one if we don't say |

Phone numbers need their country code (`+91…`). One without it is ignored, not guessed.

`moments` (`0005_moments.sql`, `features/moments`) is the shared request to talk, with the spec's names and states. The other person gets the times as buttons. Their agent looks first (`features/moments/agents.py`):

- **Before they see it:** times they are busy at are dropped. If none is left, both agents look for others.
- **"None of these":** both calendars are read again and new times are offered, never one that was turned down. This goes on until a time is agreed or the asker's days run out. The asker can then tap "Try later days".
- **Agreeing alone:** only for someone whose person tapped "Let my agent agree" (`agent_allowed`, `0007_agents_agree.sql`), and never while a calendar can't be read.

Someone with no app has no agent, so "none of these" still ends it there. Another agent can be added the same way:

```python
async def their_agent(moment: Moment) -> None:       # called once for each new request
    ...                                              # may it say yes for them, and when are they free?
    await moments.answer(context, moment, start)     # agrees, books the call and tells both people
```

`moment.windows` holds all the time the asker said would do. State `suggesting` means no time is left in it that suits both. Either person can move or cancel a call by telling their agent; the calendar event goes too (`Calendars.cancel`).

### What the chat remembers

`features/chat/recall.py` gathers the last few messages, the calls that are still ahead, and who was talked about last. With it:

- **"I'm busy then, find another time"** moves the call that was just agreed. The agent shows new times that suit both, and the agreed one stands until the yes (`agent/follow_up.py`).
- **"Cancel it"** and **"when is it?"** work the same way. A name they say always wins over the last one talked about.
- **"her", "usse"** mean the person talked about last.
- **"yes" and "no"**, typed on their own, answer what the agent just proposed. That is plain code (`agent/replies.py`).

The AI has to quote the words it took a day or a person from. If they are not in the message, code drops them. Two answers at once can never make two calls.

### Gauravi: calendars, Meet and who to call

`context.calendars` is one small class (see `Calendars` in `app/voice/context.py`):

```python
async def free(self, user_id, windows) -> list[Window]   # the parts of these windows when they are free
async def book(self, moment) -> str | None               # adds the event, and returns its Meet link
```

- `free` is asked when times are offered, and again for both people when one is picked. Return the windows unchanged for someone with no calendar. Calls agreed in the app count as busy already.
- `book` runs once for each agreed moment. If it fails, the time stands and the card asks for a pasted Meet link.
- **To put something in someone's chat**, such as a suggestion to call: `tell(context, user_id, card, about, event)` in `features/chat/inbox.py`. `CallCard(person_id=..., best_time=...)` shows a Call button.
- **Pull request 3 and this branch both have `features/chat/api.py` and `app/agent/`.** Keep this branch's, and drop `agent/loop.py`, `agent/prompts` and `TalkScreen.tsx`.
- **Nobody answered a call:** open `<RecordScreen person={...} myName={...} missedCall={{ freeUntil }} />`. It suggests a line to say, such as "I'm free till 9 pm. Call me when you can." `freeUntil` is a `Date`, and optional.
- **MCP `connect` server:** has `list_circle` and `send_thought`. Give it the actions table as `Approvals`, and approve a confirm card with `send_thought_details(...)`.

```python
server = build_connect_server(context, approvals, ToolTokens(signing_key))
app.mount("/mcp/connect", connect_app(server, public_url))   # and run server.session_manager.run() in lifespan
```

## Privacy of phone numbers

- The sender's number is off for every new link, and the sender ticks it on. Anyone holding that link can then see it, and the screen says so.
- It is never in the link, the WhatsApp preview or the request log. Cancelling the link hides it.
- The `connect` MCP server never returns anyone's number.

## What Sarvam costs

| Step | Price | Typical |
|---|---|---|
| Understanding a sentence | ₹10 in, ₹25 out per million tokens | 1 to 2 paise |
| Listening to a voice note | ₹0.49 a minute | up to 25 paise |
| Translating and reading aloud | ₹2 each per 1,000 letters | about ₹1.60 for a 30-second note |

[Prices](https://docs.sarvam.ai/api/pricing) are before GST, from 25 December 2026. `SARVAM_DAILY_RUPEES` stops all calls for the day once it is reached. The count is ours, made before each call, so Sarvam's own bill can differ slightly.

## Where this differs from the documents

| Document | Here | Why |
|---|---|---|
| Requirements: guest links last 48 hours | 7 days, set by `GUEST_LINK_DAYS`, or a day after the last time on offer | The technical spec says 7 days for thoughts |
| Spec: the listener returns start and end times | It returns a day, a part of the day and clock times, and code works out the rest | An AI can misread a date or invent one |
| Spec: Gemini as a second try | Not used. The agent asks who is meant instead | One key and one price less, for now |
| Spec: `POST /uploads` first | The file goes with `POST /v1/thoughts` | One step less on a weak connection |
| Spec: Saaras `mode=codemix` | `transcribe` | On the real API, English words inside Hindi made Mayura change the meaning |
| Spec: Mayura `modern-colloquial` | Only into Indian languages; `formal` into English | The everyday style was looser with meaning into English |
| Plan: `api/thoughts`, `api/guest` | `features/thoughts`, `features/guest` | The repo's own layout |
| Spec: a `thoughts` row has one file | Also holds translation, read-aloud and reply fields | Replies use the same pipeline |

## Not built

- Bulbul audio is kept with the thought, and not removed after 7 days.
- The interface is in English and Hindi. Thoughts can be carried into all 11 languages.
- The agent does not read a time from what Dadi says or writes. She taps one, or Om reads her answer in the chat.
- A voice note goes to the other person exactly as it was spoken to the agent. "Tell him I got the job" stays "tell him".
