# Quickstart & Validation Guide

**Purpose**: runnable validation scenarios that prove the feature works end-to-end. This is a validation/run guide; implementation details live in `tasks.md` and the implementation phase.

## Prerequisites

- Python 3.12+
- Docker + Docker Compose (for the database only — the application runs on the host)
- A Slack app with Socket Mode enabled: app-level token (`SLACK_APP_TOKEN`, scope `connections:write`), bot token (`SLACK_BOT_TOKEN`, scopes `chat:write`, `im:history`, `im:read`), subscribed to the `message.im` bot event
- A DeepSeek API key (`DEEPSEEK_API_KEY`)

## Setup

1. `cp .env.example .env` and fill `SLACK_APP_TOKEN`, `SLACK_BOT_TOKEN`, `DEEPSEEK_API_KEY`, `DATABASE_URL`, plus optional `CONTEXT_WINDOW` (default 20) and `AGENT_TIMEOUT_SECONDS`.
2. `docker compose up -d` — starts PostgreSQL 16; wait until the healthcheck reports healthy.
3. `pip install -e ".[dev]"`.
4. Apply the database schema once (one-time init command, see `tasks.md`).

## Validation commands (quality gates)

```text
pytest                       # unit + contract + integration + e2e suites
coverage report              # must show line ≥90% and branch ≥80%
ruff check .                 # lint gate
ruff format --check .        # format gate
```

A phase is considered done only when all of the above pass.

## End-to-end manual validation (reference adapters)

1. Start the service: `robo-chat run`.
2. In Slack, send a direct message to the bot: `Hello`.
3. **Expected**: the bot's reply appears in the same DM (relay round trip complete — FR-001/FR-002).
4. Send a follow-up: `What did I just say?`.
5. **Expected**: the reply reflects the earlier message — the stored context was included in the agent request (FR-015).
6. Inspect the logs: the inbound and outbound records share one correlation id, each with direction and outcome (FR-009).
7. Inspect the database: a `conversations` row keyed by the Slack channel id and ordered `messages` rows (FR-014/FR-016).
8. Confirm the logs contain no tokens, secrets, or personal message content (FR-010).

## Automated validation mapping (success criteria)

| Criterion | Where validated |
|-----------|-----------------|
| SC-001 relay adds ≤1s beyond agent time | integration test: round-trip timing with a fake agent |
| SC-002 chat swap confined to chat adapter | contract tests: core + agent side pass unchanged with a replacement chat fake |
| SC-003 agent swap confined to agent adapter | contract tests: core + chat side pass unchanged with a replacement agent fake |
| SC-004 100% traceable by correlation id | e2e test: shared correlation id on both legs in log records |
| SC-005 zero silent failures | unit tests: every error path produces a user-visible message |
| SC-006 0% secrets in logs | unit tests: redaction excludes tokens/personal content |
| SC-007 correct per-chat context, zero cross-chat leakage | integration + e2e: per-chat context asserted; two-chat isolation test |

## Key references

- Internal message shape: `contracts/message-format.md`
- Boundary interfaces: `contracts/chat-adapter.md`, `contracts/agent-adapter.md`, `contracts/context-store.md`
- Persistent schema: `data-model.md`
