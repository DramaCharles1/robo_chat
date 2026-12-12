# Phase 0 Research: Chat-Agent Agnostic Bridge

Consolidated decisions for all open Technical Context items. Format: Decision / Rationale / Alternatives considered.

## Decision 1: Language and runtime

- **Decision**: Python 3.12 with asyncio throughout.
- **Rationale**: Ruff (the mandated quality gate) targets Python; the Slack async SDK and HTTP calls to DeepSeek are naturally async; a single-service relay needs no multi-language stack.
- **Alternatives considered**: TypeScript/Node (Slack SDK parity, but Ruff gate points to Python); Go (higher ceremony for v1 scope).

## Decision 2: Database

- **Decision**: PostgreSQL 16, provisioned via Docker Compose; only the database is containerized.
- **Rationale**: User directive (Docker/docker compose for the DB, app on host). Relational model fits chat-id-keyed context (`conversations`/`messages`), strong ordering per chat, and Compose gives one-command provisioning with a healthcheck for integration/E2E tests.
- **Alternatives considered**: SQLite (simpler but awkward in a container and weaker under concurrent writes); MySQL/MariaDB (no advantage for this schema).

## Decision 3: Slack connectivity (reference chat adapter)

- **Decision**: Slack Socket Mode with the async Slack SDK (`slack_sdk.socket_mode.SocketModeClient` + `AsyncWebClient`).
- **Rationale**: Socket Mode connects over WebSocket — no public HTTP endpoint required, ideal for a bridge process. App-level token (`xapp-`, scope `connections:write`) opens the socket; bot token (`xoxb-`, scopes `chat:write`, `im:history`, `im:read`) sends replies and reads direct messages. Subscribing to the bot event `message.im` receives 1:1 DMs only, matching the v1 1:1 scope.
- **Alternatives considered**: Events API (requires a public HTTPS endpoint — unneeded infrastructure); RTM (legacy, deprecated direction).

## Decision 4: DeepSeek (reference agent adapter)

- **Decision**: OpenAI-compatible chat completions: `POST https://api.deepseek.com/chat/completions`, header `Authorization: Bearer <DEEPSEEK_API_KEY>`, body `{"model": "deepseek-flash", "messages": [{"role", "content"}...], "stream": false}`; reply read from `choices[0].message.content`.
- **Rationale**: Verified against DeepSeek API docs. A single non-streaming call matches the v1 single-message constraint; the adapter enforces the request timeout (FR-008).
- **Alternatives considered**: DeepSeek's Anthropic-compatible endpoint (also offered) — rejected because the OpenAI shape is the most common and eases future agent adapters.

## Decision 5: Adapter extensibility pattern

- **Decision**: Python `Protocol` interfaces in `ports/` (`ChatAdapter`, `AgentAdapter`, `ContextStore`); the core relay imports only ports.
- **Rationale**: Satisfies FR-003/FR-004/FR-021 — new adapters ship as separate features without touching the core. Protocols are trivially fake-able in tests.
- **Alternatives considered**: ABCs with registration (more ceremony, same result); plugin discovery (YAGNI for v1).

## Decision 6: Conversation context storage

- **Decision**: Two tables — `conversations` (one row per chat_id) and `messages` (append-only history referencing chat_id); the context window query returns the most recent N messages ordered by insertion.
- **Rationale**: Implements FR-014…FR-017 with the chat_id as the unique key; indefinite retention (FR-020) is the no-op default; window sizing is a query-time concern (FR-018).
- **Alternatives considered**: Single table (loses conversation-level metadata); JSON blob per chat (weaker typing and queries).

## Decision 7: Testing strategy and coverage gates

- **Decision**: Four levels — unit (fakes, no network), contract (ports + message format), integration (component pairs: chat adapter ↔ core, core ↔ context store, core ↔ agent adapter, all with general-purpose fakes; context-store integration uses the real Postgres from Compose), and e2e (full loop with fake chat + fake agent + real Postgres). Coverage gates enforced from coverage JSON: line ≥90%, branch ≥80%. A phase is done only when tests and Ruff pass.
- **Rationale**: Constitution IV demands contract tests and at least one E2E with test doubles; the user gates add explicit thresholds; general-purpose fakes keep the suite independent of Slack/DeepSeek so it validates the layer, not the vendors.
- **Alternatives considered**: VCR-recorded vendor traffic (couples the suite to reference adapters — rejected); unit tests only (insufficient for a relay layer).

## Decision 8: Code quality gate

- **Decision**: Ruff as linter and formatter (`ruff check .` and `ruff format --check .`), configured in `pyproject.toml`, enforced alongside tests as the phase-completion gate.
- **Rationale**: User requirement; one fast tool covers lint + format.
- **Alternatives considered**: black + isort + flake8 (three tools for the same result).

## Decision 9: Observability

- **Decision**: stdlib `logging` with a JSON formatter; every relay round trip carries a `correlation_id` emitted on both legs with direction and outcome (FR-009); a redaction step excludes secrets, tokens, and personal message content (FR-010).
- **Rationale**: Structured, traceable logs with the simplest available tool (constitution V, YAGNI).
- **Alternatives considered**: structlog (nicer API, extra dependency — unnecessary for v1).

## Decision 10: Configuration

- **Decision**: Environment variables read and validated at startup (`SLACK_APP_TOKEN`, `SLACK_BOT_TOKEN`, `DEEPSEEK_API_KEY`, `DATABASE_URL`, `CONTEXT_WINDOW`, `AGENT_TIMEOUT_SECONDS`), exposed through a small config module; documented in `README.md` and `.env.example`.
- **Rationale**: Constitution technical constraints — credentials via configuration/environment, never hard-coded.
- **Alternatives considered**: Config files (unneeded complexity for v1).
