# Voice and the guest page

Om's half: record a thought in one language, and someone with no app hears it in their own and answers.

```
record ─► POST /v1/thoughts ─► saved, answered at once
                 └─ background: Saaras (words) ─► Mayura (translate) ─► Bulbul (read aloud)
share  ─► POST /v1/thoughts/{id}/link ─► WhatsApp ─► /g/{token} ─► guest replies ─► same pipeline back
```

The real voice never waits for AI. If Sarvam is down, the link still opens and the voice still plays.

## Run it

```bash
cp .env.example .env          # add SARVAM_API_KEY; keep APP_ENV=development
cd frontend && npm install && npm run build
cd ../backend && uv sync
uv run python -m app.voice.check_sarvam                      # one real call to each model
uv run uvicorn app.voice.dev:app                             # http://localhost:8000/record.html
```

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

**Akshat, app and login.** One call adds every route. Until `current_user` is passed, everyone is refused.

```python
context = build_context(get_voice_settings(), directory=directory, pool=pool)
install_voice(app, context, current_user=current_user)   # current_user returns the user's UUID
```

- **Database:** `make_pool(url)` in `app/db/pool.py` gives the pool; open it in the app's `lifespan`, as `app/voice/dev.py` does. `python -m app.db.migrate` runs every file in `db/migrations` once, in number order. It is written for Supabase too, but not tried there yet. The files are proposals for the shared schema, and `0001_thoughts.sql` has the foreign key to add once `people` exists. Use Supabase's direct or session connection.
- **Frontend:** the route `/thought/new` shows `<RecordScreen person={...} myName={...} />`. Call `setSignedInHeaders` from `voice/http.ts` once with the login header. The guest page is its own entry, `guest.html`.
- **Deploy:** serve `frontend/dist` from the same host, and set `PUBLIC_URL` to the public `https` address. Set Sarvam's data retention to 0 days in its dashboard before anyone real records.

**Vaishnavi, people.** Two optional phone numbers, both with their country code (`+91…`; a number without one is ignored, not guessed):

- `Profile.phone`, the user's own number. With it, the sender can tick "Let Dadi call me", and her page shows a Call button.
- `Person.whatsapp_phone`, if they use WhatsApp. With it, "Send on WhatsApp" opens on their chat, so there is nobody to pick.

`directory` is a small class with `person`, `people` and `profile` (see `Directory` in `app/voice/context.py`). Please ask for `gender` on both the profile and the person, as an optional choice: Hindi verbs change with the speaker, and Mayura picks one if we don't say. `<Replies person={...} myName={...} />` shows what someone sent back, for the person screen.

**Gauravi, calls and agent.**

- **Nobody answered:** open `<RecordScreen person={...} myName={...} missedCall={{ freeUntil }} />`. It suggests a line to say, such as "I'm free till 9 pm. Call me when you can." `freeUntil` is a `Date`, and optional.
- **Dadi's free time (flow F):** add a function to `context.on_reply`. It gets each reply once its words are written, ready for the Reply reader.
- **MCP `connect` server:** has `list_circle` and `send_thought`. Give it the actions table as `Approvals`, and approve a confirm card with `send_thought_details(...)`.

```python
server = build_connect_server(context, approvals, ToolTokens(signing_key))
app.mount("/mcp/connect", connect_app(server, public_url))   # and run server.session_manager.run() in lifespan
```

## Privacy of phone numbers

- The sender's number is off for every new link, and the sender ticks it on. Anyone holding that link can then see it, and the screen says so.
- It is never in the link, the WhatsApp preview or the request log. Cancelling the link hides it.
- The `connect` MCP server never returns anyone's number.

## Where this differs from the documents

| Document | Here | Why |
|---|---|---|
| Requirements: guest links last 48 hours | 7 days, set by `GUEST_LINK_DAYS` | The technical spec says 7 days for thoughts |
| Spec: `POST /uploads` first | The file goes with `POST /v1/thoughts` | One step less on a weak connection |
| Spec: Saaras `mode=codemix` | `transcribe` | On the real API, English words inside Hindi made Mayura change the meaning |
| Spec: Mayura `modern-colloquial` | Only into Indian languages; `formal` into English | The everyday style was looser with meaning into English |
| Plan: `api/thoughts`, `api/guest` | `features/thoughts`, `features/guest` | The repo's own layout |
| Spec: a `thoughts` row has one file | Also holds translation, read-aloud and reply fields | Replies use the same pipeline |

## Not built

- Bulbul audio is kept with the thought, and not removed after 7 days.
- The interface is in English and Hindi. Thoughts can be carried into all 11 languages.
