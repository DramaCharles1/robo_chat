# Implementation Plan: Chat-Agent Agnostic Bridge (robo_chat)

**Branch**: `001-chat-agent-agnostic-bridge` | **Date**: 2026-12-10 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-chat-agent-agnostic-bridge/spec.md`

## Summary

robo_chat is a thin, agnostic bridge between a chat application and an agent. v1 delivers a Python 3.12 asyncio service that relays 1:1 text messages between Slack (reference chat adapter) and the DeepSeek chat API (reference agent adapter), while persisting per-chat conversation context in PostgreSQL provisioned via Docker Compose (database-only containerization; the application runs on the host). New chat and agent adapters can be added later as separate features without modifying the core relay. Quality gates: pytest (unit / contract / integration / end-to-end) with line coverage ≥90% and branch coverage ≥80%, plus Ruff lint and format checks; a phase is complete only when all tests and code-quality checks pass.

## Technical Context

**Language/Version**: Python 3.12 (asyncio)

**Primary Dependencies**: slack_sdk (Socket Mode + AsyncWebClient) for the reference chat adapter; httpx for DeepSeek HTTP calls; SQLAlchemy 2.x with asyncpg for PostgreSQL access; pytest, pytest-asyncio, pytest-cov for testing; Ruff for linting and formatting.

**Storage**: PostgreSQL 16, provisioned via Docker Compose. Only the database is containerized; the application itself runs on the host.

**Testing**: pytest with pytest-asyncio. Coverage gates enforced via pytest-cov/coverage: line coverage ≥90%, branch coverage ≥80%. Contract tests cover the boundary interfaces; integration tests cover each component pair (chat adapter ↔ core, core ↔ context store, core ↔ agent adapter) using general-purpose fakes rather than Slack/DeepSeek-specific doubles; one end-to-end test exercises the full chat → core → agent → core → chat flow with test doubles and the real database.

**Target Platform**: Linux host; PostgreSQL 16 container via Docker Compose.

**Project Type**: long-running service (Python package with a CLI entry point).

**Performance Goals**: relay adds no more than 1 second per round trip beyond agent processing time (SC-001).

**Constraints**: single-message (non-streaming) agent replies in v1; text-only, 1:1 conversations; one chat adapter + one agent adapter per deployment; no secrets or personal message content in logs; credentials only from environment/configuration; database-only containerization.

**Scale/Scope**: v1 single deployment; context window defaults to the most recent 20 messages (configurable); conversation context retained indefinitely in v1.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Assessment | Design commitment |
|---|---|---|
| I. Thin Bridge | PASS | Core relay depends only on boundary interfaces; all Slack-specific and DeepSeek-specific code lives in adapters; no agent/business logic in robo_chat. |
| II. Documented Code | PASS | Docstrings on every public module/class/function and config option; README and quickstart updated in the same change; documentation tasks included in every user story's task list. |
| III. Tested Code | PASS | TDD red-green-refactor; regression tests for fixes; coverage gates line ≥90% / branch ≥80% are stricter than the constitution minimum. |
| IV. Contract & Integration Testing at Boundaries | PASS | Contract tests for chat-adapter, agent-adapter, context-store, and message-format; fakes replace Slack/DeepSeek so tests run without network or live services; one E2E test with test doubles covers the full flow. |
| V. Simplicity & Observability | PASS | Simplest design per requirement (stdlib logging with JSON formatter + correlation identifier); errors surfaced explicitly, never silently swallowed; secrets/personal content excluded from logs. |
| Technical Constraints | PASS | Stack recorded here (constitution requirement); credentials via environment/configuration only; all inbound chat messages and agent responses validated at boundaries as untrusted. |

No violations → no Complexity Tracking entries required.

*Post-Phase-1 re-check (2026-12-10)*: Data model and contracts keep the core relay platform-agnostic, the test strategy remains double-driven and vendor-independent, and observability/validation constraints are carried into the contracts. Gates still pass.

## Project Structure

### Documentation (this feature)

```text
specs/001-chat-agent-agnostic-bridge/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/           # Phase 1 output
│   ├── message-format.md
│   ├── chat-adapter.md
│   ├── agent-adapter.md
│   └── context-store.md
└── tasks.md             # Phase 2 output (/speckit-tasks — not created by /speckit-plan)
```

### Source Code (repository root)

```text
pyproject.toml            # package metadata, Ruff config, pytest/coverage config
docker-compose.yml        # PostgreSQL 16 service only (healthcheck, volume, env)
.env.example              # documented environment variables
README.md                 # setup, configuration, message flow (updated with behavior)
src/robo_chat/
├── __init__.py
├── config.py             # environment-driven configuration (validated at startup)
├── core/
│   ├── message.py        # canonical internal Message (contract: contracts/message-format.md)
│   ├── relay.py          # chat → agent → chat orchestration, timeout, correlation id
│   └── observability.py  # structured JSON logging, correlation id, redaction
├── ports/
│   ├── chat.py           # ChatAdapter interface (contract: contracts/chat-adapter.md)
│   ├── agent.py          # AgentAdapter interface (contract: contracts/agent-adapter.md)
│   └── context.py        # ContextStore interface (contract: contracts/context-store.md)
├── adapters/
│   ├── chat/slack.py     # reference chat adapter (Slack Socket Mode)
│   └── agent/deepseek.py # reference agent adapter (DeepSeek chat completions)
└── context/postgres.py   # PostgreSQL-backed ContextStore
tests/
├── unit/                 # per-module unit tests (fakes, no network)
├── contract/             # boundary contract tests (ports + message format)
├── integration/          # component-pair tests: chat↔core, core↔context, core↔agent
└── e2e/                  # full-loop test with test doubles + real database
```

**Structure Decision**: Single Python package under `src/` (option 1). The `ports/` module holds the three boundary interfaces that make the layer agnostic; `adapters/` holds platform-specific implementations (the reference pair today, more later as separate features); `context/` holds the database-backed store. The test tree mirrors the four required test levels (unit, contract, integration, e2e), all driven by general-purpose fakes so the suite is independent of Slack/DeepSeek.

