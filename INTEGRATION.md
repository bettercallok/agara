# Integration notes — Gauravi's Day 1 output

This note lives on branch `f-calendar-nudge` and lists what is in, what is
mocked, and what each teammate needs to replace when their track lands.

## What is in (branch `f-calendar-nudge`)

**Backend** (FastAPI, Python 3.12, 48 passing tests)

- `backend/pyproject.toml` — minimal deps (fastapi, uvicorn, pydantic,
  pydantic-settings, apscheduler, httpx, python-dateutil; dev: pytest,
  pytest-asyncio, ruff). **Akshat: merge your Sarvam / Supabase / A2A deps.**
- `backend/app/main.py` — minimal FastAPI app that mounts Gauravi's routers
  and starts APScheduler on lifespan. **Akshat: this is a placeholder shell;
  replace with your spine, keep the two `include_router` and `start_scheduler`
  calls.**
- `backend/app/core/`
  - `config.py` — pydantic-settings Settings (env-driven).
  - `auth.py` — `get_current_user` returns a demo user from `X-Demo-User`
    header. **Akshat: replace with real Supabase JWT verifier.**
  - `errors.py` — `NotAllowed` / `ToolRejected` exception handlers.
  - `time_utils.py`, `matching.py`, `rhythm.py` — pure helpers, fully tested.
- `backend/app/calendar/`
  - `slots.py`, `freebusy.py`, `mock_data.py` — `MockCalendarClient` returns
    deterministic free windows (9-13, 14:30-18:30, 20-22 IST). A
    `GoogleCalendarClient` skeleton is there; **Gauravi (Day 2): wire the
    Google freebusy call against the OAuth token Akshat stores.**
- `backend/app/scheduler/`
  - `tick.py` — APScheduler job every 15 min (configurable).
  - `nudge_job.py` — the tick body: fires due reminders, picks one person,
    creates a Nudge. Fully tested.
  - `people_provider.py` — `MockPeopleProvider` returns three demo people.
    **Vaishnavi: replace with a query against the `people` table.**
- `backend/app/features/`
  - `actions/` — propose / confirm / executor registry for every agent
    write (SRS §4). This is the write guardrail.
  - `nudges/` — `GET /nudges`, `GET /nudges/{id}`. In-memory store.
  - `calls/` — `POST /calls` (returns tel:/wa.me link), `PATCH /calls/{id}`
    (records talked yes/no). In-memory store.
  - `reminders/` — `POST /reminders` proposes an action; confirm runs the
    executor to persist the Reminder; `fire_due_reminders` runs each tick.
  - `chat/api.py` — `POST /agent/chat`. The loop is pattern-matched for
    "remind me to call X when I'm free"; everything else returns a fallback
    message. **Akshat: swap `app/agent/loop.py`'s `handle_chat` for a real
    multi-step tool loop over sarvam-105b.**
- `backend/app/agent/`
  - `prompts/listener.py` and `prompts/reply.py` — the two system prompts
    the Sarvam wrapper will use. Prompt text is the contract.
  - `context.py` — `AgentContext` dataclass that code fills before the model
    runs (SRS §6, "Building a prompt").
  - `loop.py` — pattern-matcher stub to make the chat endpoint testable.
- `backend/tests/` — 48 unit + TestClient tests covering time_utils, slots,
  mock_data, matching, rhythm, actions, nudges, calls, reminders, chat, and
  the scheduler job. Run with `pytest -q`.

**Frontend** (Vite + React 18 + TypeScript, typechecks + builds clean)

- `frontend/package.json`, `tsconfig.json`, `vite.config.ts`, `index.html`,
  `src/main.tsx`, `src/App.tsx` — minimal shell. **Akshat: replace
  `App.tsx` with your real router + auth gate.**
- `src/api/client.ts` — hand-written fetch wrapper with types mirroring the
  backend models. **Akshat: replace with your OpenAPI-generated client when
  it lands.**
- `src/components/ConfirmCard.tsx` — shared confirm card component used by
  Talk; **Vaishnavi/Om: reuse for your flows' confirm cards.**
- `src/features/chat/TalkScreen.tsx` — text-in, reply + card out.
- `src/features/nudges/NudgeScreen.tsx` — opens from a push tap, shows
  person + reason + Call button.
- `src/features/calls/MomentScreen.tsx` — "did you two talk?" yes/no.
  Yes → recorded; No → stubbed message (Om picks up draft-message flow).

**Env vars added** (see `.env.example`):
`CALENDAR_PROVIDER`, `SCHEDULER_TICK_MINUTES`, `DAILY_NUDGE_LIMIT`,
`QUIET_HOURS_START`, `QUIET_HOURS_END`, `DEFAULT_TZ`.

---

## For Akshat — the integrator

1. **Deps:** merge the backend `pyproject.toml` with your Sarvam, Supabase
   (supabase-py or direct psycopg), A2A (`a2a-sdk`), and MCP SDK (`mcp`) deps.
2. **Auth:** replace `backend/app/core/auth.py:get_current_user` with a real
   Supabase JWT verifier. The dependency name stays the same.
3. **DB:** every feature has a `queries.py` with an in-memory dict. Replace
   each `put/get/set_state/clear` with the corresponding Supabase/SQL
   calls. Executors in `actions/service.py` already route through these
   `queries.py` modules, so the swap is local.
4. **Sarvam:** replace `app/agent/loop.py:handle_chat` with a multi-step
   tool loop using sarvam-105b. Use the Listener prompt (`app/agent/prompts/
   listener.py`) and finish with the Reply prompt (`.../reply.py`). The
   tool schemas should match the `arguments` dicts the backend already
   expects (see each feature's `service.py`).
5. **main.py / main.tsx shells:** replace both with your real spines. Keep
   the router mounts and `start_scheduler` on lifespan.
6. **Generated types:** emit TS types from FastAPI's OpenAPI into
   `frontend/src/api/`. The hand-written client there will be replaced.

## For Vaishnavi

1. **People provider:** `backend/app/scheduler/people_provider.py` —
   replace `MockPeopleProvider` with a query that returns `PersonRhythm`
   objects from the `people` table scoped to `user_id`. The scheduler and
   nudge job already use this interface, so no further changes needed.
2. **Calls — phone lookup:** `backend/app/features/calls/api.py` accepts
   `person_name` and `phone` in the request body (see the TODO). Once
   `/people` is live, let the frontend send just `person_id` and resolve
   name + phone server-side in `service.start_call`.
3. **Memories + sparks + plans + A2A:** the actions pipeline is ready — to
   add a new agent write, call `actions.service.register_executor(tool, fn)`
   at import time and `actions.service.propose_action(...)` from your API
   layer.
4. **Shared frontend component:** `src/components/ConfirmCard.tsx` is
   reusable for your plan + spark confirm cards.

## For Om

1. **Voice entry to chat:** `POST /agent/chat` currently takes `{text,
   language}`. When Saaras is hooked up, add an optional `{voice_url}` to
   the same endpoint and hand the audio to your Saaras client before
   calling `handle_chat`. Alternatively expose a new `POST /agent/voice`.
2. **Missed call message draft:** `MomentScreen.tsx` punts to "we'll draft
   a message" when the user says they didn't talk. Add a draft-message
   flow that opens a wa.me link with pre-filled text (SRS flow C).
3. **Reminder prompt text:** the agent currently writes "Remind you to
   call X at your next free time?". When Bulbul is live, read that text
   aloud as a confirm option.

---

## For Gauravi — Day 2 pick-up

- Replace `GoogleCalendarClient` stub with a real Google Calendar freebusy
  call. Tokens come from Akshat's OAuth store.
- Wire the "couldn't talk → draft" path so the Moment screen's No branch
  calls Om's draft-message endpoint.
- Add the memory-aware reason line (right now the nudge reason only
  uses last-talked days; after Vaishnavi's memories land, use one memory
  per SRS flow A step 3).
- Flow D (remember): short /memories write via actions pipeline.

## How to run

```powershell
# backend
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -e .
.\.venv\Scripts\python -m pytest -q          # 48 pass
.\.venv\Scripts\uvicorn app.main:app --reload --port 8000

# frontend (separate terminal)
cd frontend
npm install
npm run typecheck                            # exit 0
npm run dev                                  # http://localhost:5173
```

The dev server proxies `/actions`, `/nudges`, `/calls`, `/reminders`,
`/agent` to the FastAPI backend.

## Demo tour

1. `http://localhost:5173/talk` — type "remind me to call Dadi when I'm free".
2. The reply shows a confirm card. Click Yes → `POST /actions/{id}/confirm`
   runs the reminder executor, the reminder lands in the pending store.
3. The APScheduler tick fires every 15 min. When "now" is in a mock free
   slot, the reminder fires and a Nudge is created (see server logs).
4. `http://localhost:5173/nudge/<nudge_id>` opens the nudge screen; Call
   launches tel:+91... or wa.me and jumps to Moment.
5. Moment records yes/no via `PATCH /calls/{id}`.
