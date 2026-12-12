# robo_chat

robo_chat is a thin, agnostic bridge between a chat application and an agent. It translates, routes, and relays 1:1 text messages between the two sides while storing per-chat conversation context in PostgreSQL, keyed by a chat identifier.

The layer is designed to be agnostic: chat-specific and agent-specific handling lives in swappable **adapters** behind fixed interfaces, so new chat applications and agents can be added later without touching the core relay.

## Message flow

```text
user ──► chat app ──► chat adapter ──► core relay ──► agent adapter ──► agent
                        (normalizes)      │  ▲                        (invokes)
                                          ▼  │
                                     context store (PostgreSQL)
                                          │
   user ◄── chat app ◄── chat adapter ◄──┘ (reply, same conversation)
```

1. A user sends a text message in the chat app.
2. The chat adapter normalizes it into the canonical internal message format and hands it to the core relay.
3. The relay loads the stored context window (default: the most recent 20 messages) for that chat and sends the window plus the new message to the agent adapter.
4. The agent adapter invokes the agent (single non-streaming call) and returns the reply text.
5. The relay posts the reply back to the originating conversation via the chat adapter and stores both messages in the context database.
6. Every relay round trip is logged with a shared correlation identifier (direction + outcome); secrets and personal message content are never logged.

## Prerequisites

- Python 3.12+
- Docker + Docker Compose (for the database only — the application runs on the host)
- A Slack app with Socket Mode enabled (reference chat adapter): app-level token with the `connections:write` scope, bot token with the `chat:write`, `im:history`, and `im:read` scopes, subscribed to the `message.im` bot event (1:1 direct messages)
- A DeepSeek API key (reference agent adapter)

## Setup

```sh
cp .env.example .env        # then fill in the values
docker compose up -d        # start PostgreSQL 16; wait for the healthcheck
python3 -m pip install -e ".[dev]"
robo-chat init-db           # create the database schema (one-time)
```

Run the service:

```sh
robo-chat run
```

### Slack app setup (reference chat adapter)

1. Create a Slack app at api.slack.com and enable **Socket Mode** (Settings → Socket Mode).
2. Add an **App-Level Token** with the `connections:write` scope — this is `SLACK_APP_TOKEN` (`xapp-...`).
3. Add **bot token scopes**: `chat:write`, `im:history`, `im:read` — the bot token is `SLACK_BOT_TOKEN` (`xoxb-...`).
4. Under **Event Subscriptions**, enable events and subscribe to the bot event `message.im` (1:1 direct messages — the v1 scope).
5. Install the app to your workspace and DM the bot to start a conversation.

### DeepSeek setup (reference agent adapter)

Create an API key at platform.deepseek.com and set it as `DEEPSEEK_API_KEY`. The adapter calls `https://api.deepseek.com/chat/completions` (OpenAI-compatible) with model `deepseek-flash`, non-streaming.

## Configuration

All configuration comes from environment variables (never hard-coded):

| Variable | Default | Purpose |
|----------|---------|---------|
| `DATABASE_URL` | `postgresql+asyncpg://robo_chat:robo_chat@localhost:5432/robo_chat` | PostgreSQL connection string |
| `SLACK_APP_TOKEN` | — | Slack app-level token (`xapp-...`) for Socket Mode |
| `SLACK_BOT_TOKEN` | — | Slack bot token (`xoxb-...`) for reading/replying in DMs |
| `DEEPSEEK_API_KEY` | — | DeepSeek API key (Bearer auth) |
| `CONTEXT_WINDOW` | `20` | Number of most recent messages sent with each agent request |
| `AGENT_TIMEOUT_SECONDS` | `60` | Timeout for each agent request |
| `MAX_MESSAGE_LENGTH` | `4000` | Maximum accepted message length (inbound and agent replies) |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `robo_chat` | Used by `docker-compose.yml` only |

## Quality gates

A phase is considered done only when all of these pass:

```sh
pytest                       # unit + contract + integration + e2e suites
bash scripts/check-coverage.sh   # line coverage >= 90%, branch coverage >= 80%
ruff check .                 # lint gate
ruff format --check .        # format gate
```

## Project structure

```text
src/robo_chat/
├── core/          # canonical message, relay orchestration, observability
├── ports/         # ChatAdapter / AgentAdapter / ContextStore interfaces
├── adapters/      # reference implementations: chat/slack.py, agent/deepseek.py
├── context/       # PostgreSQL-backed conversation context store
└── config.py      # environment configuration (validated at startup)
tests/
├── unit/          # unit tests with fakes (no network)
├── contract/      # boundary contract tests
├── integration/   # component-pair tests (chat↔core, core↔context, core↔agent)
└── e2e/           # full-loop test with test doubles + real database
```

## Extending robo_chat

robo_chat is designed so new chat applications and agents can be added as
separate features without touching the core relay.

### Adding a new chat adapter

1. Implement the `ChatAdapter` port — `start(handler)`, `stop()`, and
   `send_reply(chat_id, text)` — and normalize inbound platform messages into
   the canonical `Message` via `robo_chat.core.message.make_message` (see
   `specs/001-chat-agent-agnostic-bridge/contracts/chat-adapter.md`).
2. Place the implementation in `src/robo_chat/adapters/chat/`.
3. Wire it into `src/robo_chat/cli.py` (`_run`) and document any new
   environment variables in `.env.example`.
4. Add unit tests with the platform SDK mocked, following the pattern in
   `tests/unit/test_slack_adapter.py`. The general relay suite
   (unit/contract/integration/e2e) uses vendor-independent fakes and must
   remain untouched — new adapters must pass it unchanged.

### Adding a new agent adapter

1. Implement the `AgentAdapter` port — `request(messages, timeout_seconds) -> str`
   returning the reply text and raising `AgentError`/`AgentTimeoutError` on
   failure (see `specs/001-chat-agent-agnostic-bridge/contracts/agent-adapter.md`).
   Never log tokens or message content.
2. Place the implementation in `src/robo_chat/adapters/agent/`.
3. Wire it into `src/robo_chat/cli.py` (`_run`) and document any new
   environment variables in `.env.example`.
4. Add unit tests with the platform SDK mocked, following the pattern in
   `tests/unit/test_deepseek_adapter.py`. The general relay suite must pass
   unchanged.

## Documentation

- Feature specification and design artifacts: `specs/001-chat-agent-agnostic-bridge/`
- Validation guide: `specs/001-chat-agent-agnostic-bridge/quickstart.md`
