# Agara (AI Atlas)

An app that helps you actually talk to the people you care about.

You tell your agent who you want to talk to, typed or spoken. It finds a time with them, and you both just turn up for the call.

> **You:** "Riya se is hafte baat karni hai."
>
> **Agara:** shows what it understood, and asks before sending anything.
>
> **Riya:** gets your voice note and up to three times to choose from, and taps one.

Not everyone needs the app:

| They have | What happens |
|---|---|
| Agara | The question arrives in their own chat |
| Only WhatsApp | You send them a link. They hear your voice, read and hear it in their own language, and tap a time. No account needed |
| Neither | You get a good time to call them, and a Call button |

## What works today

It runs on a computer with two demo accounts. It has not been tried on a real phone, and there is no login yet.

| Part | State |
|---|---|
| Chat that understands a typed or spoken request, in English and Hindi | Works |
| Voice notes, written down, translated and read aloud in 11 languages | Works |
| Web page for someone with no app: listen, answer, pick a time, call back | Works |
| Data kept in Postgres | Works locally, not tried on Supabase |
| Google Calendar, Meet links made for you, and who to call next | In progress. For now, one of you pastes the Meet link |
| Login, the home screen and a public address | Not started |
| Adding your own people, and linking two accounts | Not started |
| Their agent answering for them, once they allow it | Not started |
| The board: what you're watching, reading and making | Later |

## Run it

You need [uv](https://docs.astral.sh/uv/) and Node 22.12 or newer. To understand and translate what people say, it also needs a [Sarvam](https://www.sarvam.ai/) API key.

```bash
cp .env.example .env                 # then add your SARVAM_API_KEY
cd frontend && npm install && npm run build
cd ../backend && uv sync
uv run uvicorn app.voice.dev:app
```

Open these side by side, and ask Riya for a time:

- <http://localhost:8000/chat.html> is Om's chat
- <http://localhost:8000/chat.html?as=riya> is Riya's chat

Add `lang=hi` for Hindi, as in `chat.html?lang=hi`.

- **Without a key** it still runs. Voices play, but nothing is understood or translated, so you tap a name instead.
- **Without a database** everything is forgotten when the server stops. [Keep it in Postgres](docs/voice-guest.md#keep-thoughts-after-a-restart) with Docker.
- **Sarvam costs money.** All calls stop at ₹50 a day. Change `SARVAM_DAILY_RUPEES` in `.env`.

**Never put this demo on a public address.** Anyone could open it as Om or Riya.

## Test it

```bash
cd backend && uv run pytest          # free: Sarvam is replaced by a stand-in
cd ../frontend && npm test
```

The database tests are skipped unless Docker is running a [test database](docs/voice-guest.md#run-it).

## Stack

| Part | Choice |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | FastAPI, Python 3.12 |
| Database | Postgres: Docker on your computer, Supabase when deployed |
| Files and login | Supabase |
| AI | Sarvam: `sarvam-105b`, `saaras:v4`, `mayura:v1`, `bulbul:v4-flash` |
| Agent tools | MCP Python SDK |

The AI only fills in a form. Code checks it, works out the times, and sends nothing before you say yes.

## Structure

```
backend/
  app/
    agent/            turns a sentence into a request, and works out times
    voice/            speech, translation, files, the spending limit, and
                      install_voice(), which adds every route to an app
    features/
      chat/           the chat, and what appears in it
      moments/        one request to talk, shared by both people
      thoughts/       voice notes, photos and written lines
      guest/          links that open without an account
    mcp/              lets other AI apps send a thought
    db/               runs the database files
  db/migrations/      numbered SQL, including who may read each row
  tests/
frontend/
  chat.html           the chat
  record.html         record a thought without the chat
  guest.html          the page someone opens from WhatsApp
  src/
    features/         the screens: chat, thoughts, guest
    voice/            recorder, player and words in each language
docs/
  voice-guest.md      how it works, and how to plug in your part
```

Folders that hold only a `.gitkeep` are waiting for their feature.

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
- Number database files from your own range, and never edit one that someone has already run.
- No passwords or keys in chat or in the repo. Copy `.env.example` to `.env`.

## A feature is done when

- It works on a phone at the deployed link.
- Its tests pass, including who must *not* see the data.
- Failure shows a clear message.
- One teammate has reviewed it.
