# AI Atlas

Agents find the moment, and people just talk. AI Atlas helps you call the family and friends you care
about. Your agent compares both sides' free time, and the other person only has to tap one.

This is version 1, built with FastAPI, Postgres, A2A between agents, and MCP for the calendar. The
decisions behind it are in the [implementation plan](docs/PLAN.md).

## Run it

You need Docker.

```bash
cp .env.example .env
```

Fill in `SECRET_KEY` and `POSTGRES_PASSWORD` (run `openssl rand -hex 32` for each), then:

```bash
docker compose up -d --build
```

Open http://localhost:8000. The API reference is at http://localhost:8000/docs.

### Optional parts

| Set in `.env` | Turns on | Without it |
|---|---|---|
| `ANTHROPIC_API_KEY` | Reading free text ("Thursday after dinner"), drafting messages, finding dates in notes | Times are picked by hand, replies are passed on word for word, reminder days are chosen by hand |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Busy times and Meet links | Call hours, phone and WhatsApp still work |
| `PUBLIC_BASE_URL` | Links that open on another phone | Links only work on this computer |

After changing `.env`, run `docker compose up -d` again.

For Google, enable the Calendar API and register `<PUBLIC_BASE_URL>/api/calendar/callback` as a redirect
address. The app asks for `calendar.freebusy` and `calendar.app.created` only, so it cannot read events.

## How it fits together

| Container | Job |
|---|---|
| `api` | Web app, JSON API, and the A2A endpoint for every agent (`/a2a/{agent_id}`) |
| `calendar-mcp` | MCP server for Google Calendar. Not reachable from outside |
| `worker` | Expiry, one reminder, "Did you two get to talk?", nudges, and catching up after a lost push |
| `migrate` | Applies database changes, then exits |
| `db` | Postgres 17 |

| Code | What is there |
|---|---|
| `src/agara/matching.py` | Time matching. Plain functions, no AI |
| `src/agara/agent/asks.py` | The asker's agent |
| `src/agara/agent/inbound.py` | The receiving agent |
| `src/agara/agent/ai.py` | The only place that calls a language model |
| `src/agara/gateway/` | A2A client and server |
| `src/agara/cal/` | Calendar MCP server and client |
| `src/agara/api/` | JSON API |
| `src/agara/web/` | Web app and the page behind a WhatsApp link |

## Develop

You need [uv](https://docs.astral.sh/uv/) and a Postgres for the tests, which empty its tables.

```bash
docker run -d --name agara-test-db -e POSTGRES_USER=agara -e POSTGRES_PASSWORD=agara -e POSTGRES_DB=agara_test -p 127.0.0.1:55432:5432 postgres:17-alpine
```

```bash
DATABASE_URL=postgresql+asyncpg://agara:agara@localhost:55432/agara_test SECRET_KEY=$(openssl rand -hex 32) uv run alembic upgrade head
```

```bash
uv run pytest
```

The numbers from "How we know it works":

```bash
docker compose exec worker python -m agara.metrics
```

## Before real users

- Put it behind HTTPS and set `PUBLIC_BASE_URL` to that address. Sign-in cookies then become secure-only.
- Set `FORWARDED_ALLOW_IPS` to your proxy's address, or the per-address limits treat everyone as one visitor.
- Keep `SECRET_KEY` safe and backed up. Notes and Google access cannot be read without it.
- There is no password reset or email check yet.
