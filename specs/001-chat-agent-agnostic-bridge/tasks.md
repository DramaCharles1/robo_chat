# Tasks: Chat-Agent Agnostic Bridge (robo_chat)

**Input**: Design documents from `/specs/001-chat-agent-agnostic-bridge/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: INCLUDED — explicitly requested (coverage gates line ≥90% / branch ≥80%, component integration tests, E2E tests) and mandated by the project constitution (TDD red-green-refactor, contract tests, E2E with test doubles, test + documentation tasks per user story).

**Quality gate (every phase)**: A phase is considered done only when `pytest`, coverage (line ≥90%, branch ≥80%), `ruff check .`, and `ruff format --check .` all pass for the phase's changes.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (e.g., US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- Single Python package: `src/robo_chat/` and `tests/` at repository root (per plan.md)

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project initialization and basic structure

- [X] T001 Create Python 3.12 package skeleton with `pyproject.toml` at repository root: package `robo_chat` (src layout), dependencies `slack_sdk`, `httpx`, `sqlalchemy[asyncio]`, `asyncpg`; dev dependencies `pytest`, `pytest-asyncio`, `pytest-cov`, `ruff`; configure Ruff lint/format rules and pytest+coverage settings enforcing line coverage ≥90% and branch coverage ≥80%
- [X] T002 [P] Create `docker-compose.yml` at repository root with a single `postgres:16` service (healthcheck, named volume, `POSTGRES_*` env from `.env`) and create `.env.example` documenting `SLACK_APP_TOKEN`, `SLACK_BOT_TOKEN`, `DEEPSEEK_API_KEY`, `DATABASE_URL`, `CONTEXT_WINDOW` (default 20), `AGENT_TIMEOUT_SECONDS`, `MAX_MESSAGE_LENGTH` (default 4000)
- [X] T003 [P] Create `README.md` at repository root documenting setup, configuration options, and the chat → robo_chat → agent → chat message flow (constitution II: user-facing behavior documented)

**Checkpoint**: Setup ready. Gate: `ruff check .` and `ruff format --check .` pass on created files.

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented

**⚠️ CRITICAL**: No user story work can begin until this phase is complete

### Tests for Foundational (write first — must FAIL before implementation)

- [X] T004 [P] Write unit tests for canonical Message validation in `tests/unit/test_message.py`: non-empty `text` after trimming, `role` restricted to `user`|`agent`, non-empty `chat_id`, `text` longer than `MAX_MESSAGE_LENGTH` (default 4000) rejected per `contracts/message-format.md`
- [X] T005 [P] Write unit tests for log redaction in `tests/unit/test_observability.py`: tokens, secrets, and personal message content never appear in emitted records (FR-010)
- [X] T006 [P] Write contract tests for the three ports in `tests/contract/test_ports.py`: `ChatAdapter` (start/stop/send_reply + inbound callback), `AgentAdapter` (request(messages, timeout_seconds) → str, typed `AgentError`/`AgentTimeoutError`), `ContextStore` (get_context(chat_id, limit) / append) per `contracts/chat-adapter.md`, `contracts/agent-adapter.md`, `contracts/context-store.md`

### Implementation for Foundational

- [X] T007 Implement canonical Message in `src/robo_chat/core/message.py` per `contracts/message-format.md`: fields `correlation_id`, `chat_id`, `role`, `text`, `timestamp`; validation at construction; docstrings per constitution II
- [X] T008 Implement structured JSON logging with redaction in `src/robo_chat/core/observability.py`: every record carries `correlation_id`, direction, and outcome (FR-009); secrets/personal content excluded (FR-010)
- [X] T009 Implement the three `Protocol` interfaces in `src/robo_chat/ports/chat.py`, `src/robo_chat/ports/agent.py`, `src/robo_chat/ports/context.py` exactly per the contracts; core relay must depend only on these ports
- [X] T010 Implement environment configuration in `src/robo_chat/config.py`: read and validate `SLACK_APP_TOKEN`, `SLACK_BOT_TOKEN`, `DEEPSEEK_API_KEY`, `DATABASE_URL`, `CONTEXT_WINDOW`, `AGENT_TIMEOUT_SECONDS`, `MAX_MESSAGE_LENGTH` at startup; fail fast with a clear message when required values are missing (FR-011)
- [X] T011 Implement PostgreSQL-backed ContextStore in `src/robo_chat/context/postgres.py` per `contracts/context-store.md` and `data-model.md`: tables `conversations` (`chat_id` text primary key, `created_at`, `updated_at`) and `messages` (`id` bigserial, `chat_id` FK indexed, `correlation_id`, `role`, `content`, `created_at`); `get_context` returns the most recent `limit` (default 20) messages for a `chat_id` ordered by insertion id; `append` persists messages; strict per-chat isolation (FR-017); database-unavailable errors propagate as typed errors (retry-then-fail handled by the relay, FR-019)
- [X] T012 [P] Write integration test for the context store in `tests/integration/test_context_store.py` against the real Postgres from `docker compose up -d`: window limit applied (default 20), ordering preserved, cross-chat isolation (two chat ids never mix), indefinite retention (no deletion)

**Checkpoint**: Foundation ready — user story implementation can now begin. Gate: `pytest tests/unit tests/contract tests/integration`, coverage ≥90% line / ≥80% branch, `ruff check .`, `ruff format --check .` all pass.

## Phase 3: User Story 1 - Relay a user message to the agent and return the reply (Priority: P1) 🎯 MVP

**Goal**: Full relay loop: inbound text message → validated → stored context loaded → context window + current message sent to the agent → reply posted back to the originating conversation → both messages stored. Wired with the reference adapters (Slack + DeepSeek).

**Independent Test**: Send one DM to the bot in Slack and receive the agent's reply in the same DM; a follow-up message receives a reply that reflects the stored context; `pytest tests/` (unit+contract+integration+e2e), coverage, and Ruff gates all pass.

### Tests for User Story 1 (write first — must FAIL before implementation) ⚠️

- [X] T013 [P] [US1] Write contract test for the relay in `tests/contract/test_relay_contract.py` (renamed from `test_relay.py` to avoid module-name collision with `tests/unit/test_relay.py`): the relay interacts with fakes only through the three ports — no Slack/DeepSeek imports anywhere in core
- [X] T014 [P] [US1] Write unit tests for relay orchestration in `tests/unit/test_relay.py`: correct message content delivered to the agent (FR-001); reply routed to the originating chat (FR-002); context window + current message included in agent request (FR-015); timeout enforced (FR-008); agent error → user-visible failure (FR-007); context store unavailable → brief retry then user-visible failure, message NOT sent to agent (FR-019); both messages appended after a successful exchange (FR-016)
- [X] T015 [P] [US1] Write integration test chat adapter ↔ core in `tests/integration/test_chat_relay.py` with a general-purpose fake chat adapter: inbound messages reach the relay, `send_reply(chat_id, text)` is called with the correct chat id
- [X] T016 [P] [US1] Write integration test core ↔ agent adapter in `tests/integration/test_agent_relay.py` with a general-purpose fake agent adapter: the agent receives the canonical message list (stored context first, current message last) and its returned text becomes the reply
- [X] T017 [P] [US1] Write E2E test for the full flow in `tests/e2e/test_full_flow.py` using fake chat + fake agent + real Postgres: message round trip completes, both legs share one `correlation_id`, reply returns to the originating chat only, context rows updated

### Implementation for User Story 1

- [X] T018 [US1] Implement the relay orchestration in `src/robo_chat/core/relay.py` (depends on T007–T011): per round trip generate a `correlation_id`; validate inbound message; load context window (default 20); call `AgentAdapter.request` with window + current message and timeout; convert typed errors/timeouts into clear user-visible replies; `ChatAdapter.send_reply`; `ContextStore.append` both messages; emit both legs to the observability log (FR-009)
- [X] T019 [US1] Implement the Slack reference chat adapter in `src/robo_chat/adapters/chat/slack.py` per `contracts/chat-adapter.md`: Socket Mode client (`SLACK_APP_TOKEN`), `AsyncWebClient` (`SLACK_BOT_TOKEN`), subscribe to `message.im` events (1:1 DMs only), map inbound events to canonical Messages (validating at the boundary), reply via `chat.postMessage` to the originating channel; no Slack types leak into core
- [X] T020 [P] [US1] Implement the DeepSeek reference agent adapter in `src/robo_chat/adapters/agent/deepseek.py` per `contracts/agent-adapter.md`: `POST https://api.deepseek.com/chat/completions` with `Authorization: Bearer <DEEPSEEK_API_KEY>`, body `{"model": "deepseek-flash", "messages": [{"role", "content"}...], "stream": false}`; read reply from `choices[0].message.content`; enforce `AGENT_TIMEOUT_SECONDS`; raise typed errors; never log tokens or message content (FR-010)
- [X] T021 [US1] Implement the CLI entry point in `src/robo_chat/cli.py` (`robo-chat run` + `robo-chat init-db`): load config, wire Slack adapter + DeepSeek adapter + Postgres store + relay, graceful shutdown; document in docstring per constitution II
- [X] T022 [US1] Update `README.md`: Slack app setup (Socket Mode, scopes `connections:write`, `chat:write`, `im:history`, `im:read`, `message.im` subscription), DeepSeek key setup, and run instructions (constitution II)

**Checkpoint**: User Story 1 fully functional and testable independently — MVP. Gate: `pytest tests/`, coverage ≥90% line / ≥80% branch, `ruff check .`, `ruff format --check .` all pass.

## Phase 4: User Story 2 - Replace the chat application without touching the agent side (Priority: P2)

**Goal**: Prove chat-side agnosticism: swapping the chat application requires changes only inside the chat adapter (SC-002).

**Independent Test**: Run the full suite with chat fake B substituted for chat fake A — core, agent adapter, and context store tests all pass unchanged.

### Tests for User Story 2 (write first — must FAIL before implementation) ⚠️

- [ ] T023 [P] [US2] Write contract test for chat swap in `tests/contract/test_chat_swap.py`: two different fake chat adapters (A and B) both complete a relay round trip against the same core + agent fake + context store, with all chat-specific differences confined to the adapter implementations

### Implementation for User Story 2

- [ ] T024 [US2] Document how to add a new chat adapter in `README.md`: the ChatAdapter port obligations from `contracts/chat-adapter.md`, where to place the new adapter (`src/robo_chat/adapters/chat/`), and how it is selected via configuration (constitution II)

**Checkpoint**: US1 + US2 both work independently. Gate: `pytest tests/contract/test_chat_swap.py` plus full suite, coverage, and Ruff all pass.

---

## Phase 5: User Story 3 - Replace the agent without touching the chat side (Priority: P3)

**Goal**: Prove agent-side agnosticism: swapping the agent requires changes only inside the agent adapter (SC-003).

**Independent Test**: Run the full suite with agent fake Y substituted for agent fake X — core, chat adapter, and context store tests all pass unchanged.

### Tests for User Story 3 (write first — must FAIL before implementation) ⚠️

- [ ] T025 [P] [US3] Write contract test for agent swap in `tests/contract/test_agent_swap.py`: two different fake agent adapters (X and Y) both complete a relay round trip against the same core + chat fake + context store, with all agent-specific differences confined to the adapter implementations

### Implementation for User Story 3

- [ ] T026 [US3] Document how to add a new agent adapter in `README.md`: the AgentAdapter port obligations from `contracts/agent-adapter.md`, where to place the new adapter (`src/robo_chat/adapters/agent/`), and how it is selected via configuration (constitution II)

**Checkpoint**: US1–US3 all work independently. Gate: `pytest tests/contract/test_agent_swap.py` plus full suite, coverage, and Ruff all pass.

---

## Phase 6: User Story 4 - Trace any message across the layer (Priority: P3)

**Goal**: Operators can follow every message end to end via a shared correlation identifier (SC-004), with zero secrets in logs (SC-006).

**Independent Test**: Send one message through the E2E test and confirm the log records for both legs share one correlation id with direction and outcome, and contain no sensitive content.

### Tests for User Story 4 (write first — must FAIL before implementation) ⚠️

- [ ] T027 [P] [US4] Write unit tests for traceability in `tests/unit/test_traceability.py`: both legs of a round trip carry the same `correlation_id` with direction and outcome fields; error outcomes are recorded too; redaction strips tokens/secrets/personal content from every record

### Implementation for User Story 4

- [ ] T028 [US4] Close any observability gaps in `src/robo_chat/core/observability.py` and `src/robo_chat/core/relay.py`: every relay outcome (success, agent error, timeout, database unavailable) must emit structured records for both legs per FR-009

**Checkpoint**: All four user stories functional. Gate: full suite, coverage, and Ruff all pass.

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Final gates and validation across all user stories

- [ ] T029 [P] Run the complete quality gates across the repository: `pytest tests/`, coverage report with line ≥90% and branch ≥80%, `ruff check .`, `ruff format --check .`; fix any findings in the affected `src/` or `tests/` files
- [ ] T030 Run the end-to-end validation in `specs/001-chat-agent-agnostic-bridge/quickstart.md` with the reference adapters (Slack DM round trip, context follow-up, log correlation, database rows) and record the results in a short section of `README.md`
- [ ] T031 [P] Documentation consistency review: verify `README.md`, `specs/001-chat-agent-agnostic-bridge/quickstart.md`, and the `contracts/` files match the implemented behavior; update any drift (constitution II)

**Checkpoint**: Feature complete. Gate: all quality gates pass (tests, coverage line ≥90% / branch ≥80%, Ruff).

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately
- **Foundational (Phase 2)**: Depends on Setup — BLOCKS all user stories
- **User Story 1 (Phase 3)**: Depends on Foundational — no other story dependencies (MVP)
- **User Story 2 (Phase 4)**: Depends on US1 (exercises the working relay with a swapped chat adapter)
- **User Story 3 (Phase 5)**: Depends on US1 (exercises the working relay with a swapped agent adapter); US2 and US3 are independent of each other
- **User Story 4 (Phase 6)**: Depends on US1 (traceability of the relay); independent of US2/US3
- **Polish (Phase 7)**: Depends on all desired user stories being complete

### Within Each User Story

- Tests MUST be written and FAIL before implementation (red-green per constitution III)
- Ports/message/observability before relay; relay before adapters/CLI
- Core implementation before integration
- Phase gate (pytest + coverage + Ruff) passes before moving to the next phase

### Parallel Opportunities

- T002, T003 (Setup) can run in parallel
- T004, T005, T006, T012 (Foundational tests) can run in parallel
- T013–T017 (US1 tests) can run in parallel
- T019 (Slack adapter) and T020 (DeepSeek adapter) can run in parallel — different files
- After US1 completes: US2, US3, and US4 phases can run in parallel (if staffed)

---

## Parallel Example: User Story 1

```bash
# Launch all US1 tests together (they must FAIL first):
Task: "Write contract test for the relay in tests/contract/test_relay.py"
Task: "Write unit tests for relay orchestration in tests/unit/test_relay.py"
Task: "Write integration test chat adapter ↔ core in tests/integration/test_chat_relay.py"
Task: "Write integration test core ↔ agent adapter in tests/integration/test_agent_relay.py"
Task: "Write E2E test for the full flow in tests/e2e/test_full_flow.py"

# Then implement the relay, then launch the two reference adapters together:
Task: "Implement the Slack reference chat adapter in src/robo_chat/adapters/chat/slack.py"
Task: "Implement the DeepSeek reference agent adapter in src/robo_chat/adapters/agent/deepseek.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational (CRITICAL — blocks all stories)
3. Complete Phase 3: User Story 1
4. **STOP and VALIDATE**: full suite + coverage + Ruff gates; manual Slack DM round trip per quickstart.md
5. Demo the MVP (Slack ↔ DeepSeek with stored context)

### Incremental Delivery

1. Setup + Foundational → foundation ready
2. Add User Story 1 → validate independently → MVP (working Slack ↔ DeepSeek bridge)
3. Add User Story 2 → chat-swap proof → still green
4. Add User Story 3 → agent-swap proof → still green
5. Add User Story 4 → traceability proof → still green
6. Polish → final gates

### Parallel Team Strategy

- Team completes Setup + Foundational together
- After Foundational: Developer A takes US1 (MVP); once US1 lands, Developers B and C can take US2/US3/US4 in parallel

---

## Notes

- [P] tasks = different files, no dependencies
- [Story] label maps each task to its user story for traceability
- Every phase has a quality gate: `pytest`, coverage line ≥90% / branch ≥80%, `ruff check .`, `ruff format --check .` — a phase is done only when all pass
- Verify tests fail before implementing (red-green-refactor)
- Commit after each task or logical group
- Keep the core relay free of Slack/DeepSeek imports at all times (contract T013 guards this)
- Avoid: vague tasks, same-file conflicts, cross-story dependencies that break independence




