# Implementation plan

Source: *AI Atlas product plan* (24 Dec 2026). This covers **version 1**: build stages 1 (first call)
and 2 (personal touch). Stages 3–5 are not built, but nothing here blocks them.

## Decisions

| Question | Decision | Why |
|---|---|---|
| Backend | FastAPI, async SQLAlchemy | Asked for |
| Relational database | PostgreSQL 17 | People, permissions, asks and calls are relational and need row locks |
| Vector database | **None in v1** | Nothing in v1 searches by meaning. A person has 5–15 people and one short note per call, and a note comes back by *date*. If note search arrives later, add `pgvector` to this same Postgres |
| Agent to agent | Official `a2a-sdk` 1.x (A2A 1.0), over real HTTP | The plan says A2A from the start |
| Agent to tool | Official `mcp` 2.x, separate calendar server | Only this process reads or writes a calendar, and it takes the user from a signed token |
| AI | Claude, structured outputs, four single calls. No agent loop | "AI understands what people say. Ordinary code matches times and books calls" |
| Google scopes | `calendar.freebusy` + `calendar.app.created` | Together they *cannot* read the user's events. Calls go in a separate calendar we create |
| Client | Small web app served by FastAPI | Android/iPhone/web is an open question; all of them can use the same JSON API |
| Files | Photos and voice notes in Postgres (2 MB cap) | One thing to back up. Move to object storage when volume needs it |

## Processes (Docker Compose)

```
browser ──► api (FastAPI) ──► db (Postgres) ◄── worker (expiry, reminders, nudges)
              │  ▲                                 │
              │  └── A2A JSON-RPC between agents ◄─┘
              └────► calendar-mcp (MCP) ──► Google Calendar
```

## Two sides of an ask

The asker's agent owns an `asks` row. The other person's agent owns an `inbound_asks` row, which
**is** the A2A task. They only exchange A2A messages and never read each other's row, so an agent
hosted elsewhere can take either side later.

| Step | A2A |
|---|---|
| Asker sends `call_ask` with free windows | `SendMessage` creates a task |
| A time fits, wait for the person | `INPUT_REQUIRED` |
| No time fits, offer the asker nearby times first | `INPUT_REQUIRED` + `call_counter` (`by_person: false`) |
| Person suggests another time | `INPUT_REQUIRED` + `call_counter` (`by_person: true`) |
| Person says yes | `WORKING` + `call_accept`, pushed to the asker's agent |
| Asker's agent rechecks, books, sends `call_confirm` | `COMPLETED` |
| Slot was taken meanwhile: a fresh `call_ask` on the same task | back to `INPUT_REQUIRED` |
| Not this week / withdrawn / expired | `REJECTED` / `CANCELED` / `FAILED` |

If a push is lost, the worker polls `GetTask`, so an ask cannot get stuck.

For someone without the app there is no second agent. The asker's agent serves a page at `/r/<token>`
and the asker shares that link from their own WhatsApp.

## Rules enforced in code, not by prompt

- The model returns *local wall-clock* times. Code adds the time zone, checks ranges and matches.
- An interpreted reply is only a suggestion on screen. A tap confirms it; the model cannot book.
- Text from another person or agent is passed to people as is. In prompts it is marked as data, and
  the reply is limited to a fixed schema.
- Agents can only contact agents that approved them, for one task type, one open ask at a time.
- A muted sender sees an ordinary unanswered ask.
- A decline carries no reason.
- Private notes are encrypted at rest and never enter an A2A message or an ask.

## Not in this change

- Speech-to-text. Voice notes are recorded, delivered and played as they are; times come from call
  hours or typed text. The Claude API does not take audio, so this needs a choice of provider.
- Phone push. Notifications are stored and shown in the app; delivery depends on the client platform.
- Rituals, "free right now", rescheduling, outside agents, signed cards, public registry (stages 3–5).
