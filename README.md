# Agara (AI Atlas)

A personal assistant that helps you actually talk to and meet the people you care about.

- **Your board:** what you're watching, reading and making, plus plans, photos and to-dos. Approved friends see only what you share.
- **Your agent:** knows when you're free, tells you when to call someone, fixes plans with friends' agents, and remembers what you ask it to.

> At 7 pm your phone says, "You're free till 9. Call Mom? Her doctor visit was today."

**Status:** folder structure only; there is no code yet.

## Team

One person owns each feature completely: tables, API, agent tools, screens and tests.

| Owner | Features | Feature folders | Shared folders |
|---|---|---|---|
| Akshat | Call nudge, plans and workshops | `nudges` `plans` | `calendar/` `scheduler/` `data/` |
| Om | Agent chat, reminders, voice and memories, morning brief | `chat` `reminders` `memories` `brief` | `ai/` `agent/` |
| Gauravi | Login, people and circle, Dadi's page | `auth` `circle` `guest` | `core/` `db/` `e2e/` `.github/` |
| Vaishnavi | Board, Letterboxd and film night | `board` `films` | `frontend/src/components/` |

Feature folders have the same name in `backend/app/features/` and `frontend/src/features/`.

## Stack

| Part | Choice |
|---|---|
| Frontend | React, TypeScript, Vite, installable web app |
| Backend | FastAPI, Python 3.12, APScheduler |
| Database, files, login | Supabase |
| AI | Sarvam: `sarvam-105b`, `saaras:v4`, `mayura:v1`, `bulbul:v4-flash` |
| Agent tools | MCP Python SDK |
| Agent to agent | `a2a-sdk` |

## Structure

```
frontend/
  public/                 service worker, manifest, icons
  src/
    api/                  client and types generated from OpenAPI
    components/           Card, ConfirmCard, MicButton
    features/             auth circle guest nudges plans chat
                          reminders memories brief board films
backend/
  app/
    features/             same names as the frontend; each has
                          api, service, queries, tools and its tests
    core/                 config, auth, errors, logging
    db/                   database session
    ai/                   Sarvam client
    agent/                loop, tool registry, prompts, context builder
    calendar/             Google Calendar, free slots
    scheduler/            15-minute job
  db/migrations/          SQL named by feature, including row rules
  tests/                  privacy and phrases, which cover every feature
e2e/                      Playwright tests on two phones
data/                     workshops.json
```

## Layer rules

1. `api` checks input and calls `service`.
2. `service` holds the rules and is the only file that saves data.
3. Agent `tools` call `service`, so a button and the agent follow the same rules.
4. The agent reaches data only through tools.
5. Features use each other only through functions the team has agreed to share, never each other's tables or files.

## Working rules

- One branch per piece of work, named by feature, like `f2-push-nudge`.
- Small pull requests, one reviewer, merged the same day.
- Edit only the folders you own. Tell the group before changing a shared piece.
- No passwords or keys in chat or in the repo. Copy `.env.example` to `.env`.

## A feature is done when

- It works on a phone at the deployed link.
- Its tests pass, including who must *not* see the data.
- Failure shows a clear message.
- One teammate has reviewed it.
