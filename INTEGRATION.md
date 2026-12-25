# Integration notes — Gauravi's track (updated 25 Dec 2026)

This note lives on branch `f-calendar-nudge` and reflects the **26 Dec plan
shift** in Om's updated plan doc: chat is now the home screen owned by Om,
calls get Google Meet links via `moments`, everything is Postgres + UUIDs +
/v1 routes.

My branch rebases onto `main` **after** Om's PRs #4 (voice-guest) and #5
(call-loop) merge. Until then I've pushed prep work: the `Calendars` protocol
implementation, the migrations in my 0020-0029 range, the UUID/v1 switch, and
all of Om's superseded files already removed.

## What this branch gives you

### Backend (FastAPI, 59 passing tests)

**`app/calendar/`** — the main deliverable for the rebase.
- `calendars.py` — `Calendars` protocol (shape matches Om's
  `voice/context.Calendars`) + three concrete implementations:
  - `NoCalendars` — returns windows unchanged, `book` returns None. SRS
    default for users who haven't connected Google.
  - `MockCalendars` — uses the existing deterministic free pattern (9-13,
    14:30-18:30, 20-22 IST). Covered by tests.
  - `GoogleCalendars` — real Google Calendar v3 API calls. `free` posts to
    `/freeBusy`, `book` creates an event with `conferenceData.createRequest`
    so Google mints a Meet link. Takes a `token_provider` callable.
- `google_oauth.py` — pure OAuth helpers: `build_authorize_url`,
  `exchange_code`, `refresh_access_token`. No framework coupling.
- `tokens.py` — `MemoryTokenStore` that caches access tokens and transparently
  refreshes them. Swap for Postgres (migration 0020) once Akshat's session
  wiring lands.
- `slots.py`, `freebusy.py`, `mock_data.py` — pre-existing, still used by the
  scheduler for picking "is now a free moment?".

**`app/features/`** — my own write features, now on UUIDs + `/v1`:
- `actions/` — propose-confirm-execute guardrail for agent writes (SRS §4).
- `nudges/` — "who to call" records + `GET /v1/nudges`, `GET /v1/nudges/{id}`.
  **After rebase** these also surface as `CallCard` in chat via Om's `tell`.
- `calls/` — `POST /v1/calls` (tel:/wa.me link), `PATCH /v1/calls/{id}`
  (records talked yes/no).
- `reminders/` — `POST /v1/reminders` via actions pipeline; fires each tick.

**`app/scheduler/`**
- `tick.py` — APScheduler job every `scheduler_tick_minutes` (default 15).
- `nudge_job.py` — pure tick body: fires due reminders, picks one person,
  creates a Nudge. Enriches `last_nudged` from the store across restarts.
- `people_provider.py` — `MockPeopleProvider` with three demo people.
  **Vaishnavi: replace with a `people` table query.**

**`db/migrations/`** (Gauravi's range 0020-0029, numbered per the plan):
- `0020_calendar_accounts.sql` — Google OAuth tokens per user.
- `0021_nudges.sql`, `0022_call_logs.sql`, `0023_reminders.sql`,
  `0024_actions.sql` — with RLS policies gating to the owner.

### Frontend
- `features/nudges/NudgeScreen.tsx`, `features/calls/MomentScreen.tsx` —
  survive post-shift. The real home screen is Om's chat.
- `features/chat/TalkScreen.tsx` — dropped per the plan.
- `api/client.ts` — my hand-written fetch wrapper, to be replaced by Akshat's
  OpenAPI-generated client.

## Handoff by teammate

### Akshat — session + login + voice install
After your PR merges and mine rebases, wire things up roughly like this in
`app/main.py` (or wherever your spine lives):

```python
from app.calendar.calendars import GoogleCalendars, NoCalendars
from app.calendar.tokens import MemoryTokenStore  # swap for Postgres later
from app.voice.install import build_context, install_voice

settings = VoiceSettings(...)
tokens = MemoryTokenStore(
    client_id=settings.google_client_id,
    client_secret=settings.google_client_secret,
)
calendars = GoogleCalendars(
    token_provider=tokens.access_token,
    email_lookup=tokens.email,
) if settings.calendar_provider == "google" else NoCalendars()

context = build_context(settings, directory, pool)
context.calendars = calendars        # the only line I need from you
install_voice(app, context, current_user=your_supabase_jwt_dep)
```

Please also:
- Add OAuth routes `/v1/calendar/connect` (redirect to `build_authorize_url`)
  and `/v1/calendar/callback` (call `exchange_code`, then `tokens.save(...)`).
- Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` in
  the deployed env. Add 4 team Gmails as OAuth test users (26 Dec deadline —
  testing mode is 7 days).
- Replace `app/core/auth.py` with your Supabase JWT verifier.

### Om — chat / moments integration
- Thanks for the `Calendars` protocol shape; `GoogleCalendars` matches it
  exactly. `_is_still_free` and `_book` in `features/moments/service.py`
  should Just Work once a `GoogleCalendars` is in `ctx.calendars`.
- After the rebase I'll add a step in the scheduler that `tell`s a `CallCard`
  into the user's chat when `pick_one` picks someone, so the nudge surfaces
  there instead of my own `/v1/nudges` screen.
- The "Did you two talk?" and "before an agreed call" reminders will also go
  out as cards via `tell` — I'll use `MomentCard` for the before-call one and
  a new card type for the after-call "did it happen?" if that's okay with you.

### Vaishnavi — people / directory
- `app/scheduler/people_provider.py` returns three mock `PersonRhythm`s.
  Please provide a `PostgresPeopleProvider` that reads your `people` table
  (migration 0010-0019 range).
- Om's `voice/context.Directory` protocol is what the chat reads; `person(),
  people(), profile()`. Please implement that too, from the same table.
- My migrations 0021-0023 have `person_id uuid not null` without a FK — once
  your `people(id)` lands, add the FK (see the comment in each file).

## How to run

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q    # 59 passing
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Frontend:
```powershell
cd frontend
npm install
npm run dev
```

Set `CALENDAR_PROVIDER=mock` in `.env` for local dev; `google` only once OAuth
creds are in place.

## Day 2 pickup list (Gauravi, 27 Dec)

1. Write the `tell` call in `scheduler/nudge_job.py` so each pick posts a
   `CallCard` into the user's chat — depends on Om's PR being merged.
2. Add `app/calendar/api.py` with the OAuth connect + callback routes (I'll
   coordinate with Akshat so one of us owns it).
3. Replace `MemoryTokenStore` with a `PostgresTokenStore` reading/writing the
   `calendar_accounts` table (0020).
4. Before-call reminder: tick checks for moments with `chosen_start` within
   the next 15 min, posts a `MomentCard` nudge in chat for both people.
5. "Did you two talk?" prompt after a moment's `chosen_start + minutes`.
