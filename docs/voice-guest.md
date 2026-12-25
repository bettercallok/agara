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

This demo keeps everything in memory, so a restart clears it. `DEMO_DATA=true` starts it with a few thoughts, but with a Sarvam key that makes paid calls at every start.

While editing the frontend, also run `npm run dev` and open <http://localhost:5173/record.html>. Phones only allow the microphone on `https`, so test on the deployed link.

Tests: `uv run pytest` in `backend`, `npm test` in `frontend`. `tests/voice/test_postgres.py` explains how to run the database tests.

## Plugging it in

**Akshat, app and login.** One call adds every route. Until `current_user` is passed, everyone is refused.

```python
context = build_context(get_voice_settings(), directory=directory, pool=pool)
install_voice(app, context, current_user=current_user)   # current_user returns the user's UUID
```

- **Database:** run `thoughts.sql`, then `thoughts_links.sql`. They are proposals for the shared schema, and `thoughts.sql` has the foreign key to add once `people` exists.
- **Frontend:** the route `/thought/new` shows `<RecordScreen person={...} myName={...} />`. Call `setSignedInHeaders` from `voice/http.ts` once with the login header. The guest page is its own entry, `guest.html`.
- **Deploy:** serve `frontend/dist` from the same host, and set `PUBLIC_URL` to the public `https` address. Set Sarvam's data retention to 0 days in its dashboard before anyone real records.

**Vaishnavi, people.** `directory` is a small class with `person`, `people` and `profile` (see `Directory` in `app/voice/context.py`). Please ask for `gender` on both the profile and the person, as an optional choice: Hindi verbs change with the speaker, and Mayura picks one if we don't say. `<Replies person={...} myName={...} />` shows what someone sent back, for the person screen.

**Gauravi, agent.**

- **Dadi's free time (flow F):** add a function to `context.on_reply`. It gets each reply once its words are written, ready for the Reply reader.
- **MCP `connect` server:** has `list_circle` and `send_thought`. Give it the actions table as `Approvals`, and approve a confirm card with `send_thought_details(...)`.

```python
server = build_connect_server(context, approvals, ToolTokens(signing_key))
app.mount("/mcp/connect", connect_app(server, public_url))   # and run server.session_manager.run() in lifespan
```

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
