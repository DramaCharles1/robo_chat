# Data Model: Chat-Agent Agnostic Bridge

## Overview

robo_chat keeps two kinds of state: persistent conversation context (PostgreSQL) and transient relay state (in-process only, never persisted).

## Persistent entities (PostgreSQL)

### `conversations`

- **Purpose**: one row per chat, keyed by the chat identifier (FR-014).
- **Columns**: `chat_id` (text, primary key), `created_at` (timestamptz), `updated_at` (timestamptz).
- **Identity rule**: exactly one conversation per `chat_id` — the isolation anchor for FR-017.

### `messages`

- **Purpose**: append-only history of each conversation (FR-014/FR-016).
- **Columns**: `id` (bigserial, primary key), `chat_id` (foreign key → conversations, indexed), `correlation_id` (text, the relay round-trip identifier from FR-009), `role` (`user` | `agent`), `content` (text), `created_at` (timestamptz, default now).
- **Ordering**: `(chat_id, id)` preserves insertion order within a conversation (FR-013).
- **Context window**: `SELECT ... WHERE chat_id = ? ORDER BY id DESC LIMIT ?` — default 20, configurable (FR-018).
- **Retention**: no automatic deletion in v1 (FR-020).
- **Validation at write**: `content` non-empty after trimming; `role` restricted to the two allowed values; `chat_id` non-empty (FR-006).

## Transient relay state (in-process only)

- Each relay round trip carries a `correlation_id` plus `chat_id`, direction, and outcome; used for logs (FR-009), never persisted as relay state.
- No in-memory conversation cache in v1 — the database is the single source of truth for context (simplicity, constitution V).

## State transitions (relay round trip)

1. `received` — inbound message enters via a chat adapter.
2. `validated` — boundary validation (FR-006); invalid messages get clear feedback and stop here.
3. `context-loaded` — context window read for the chat (FR-015); if the database is unavailable: brief retry, then a user-visible failure (FR-019) and stop.
4. `sent-to-agent` — current message appended to the context window and delivered (FR-001).
5. `awaiting-reply` — agent processing; timeout enforced (FR-008).
6. `reply-received` → `posted-to-chat` — reply delivered to the originating conversation (FR-002).
7. `stored` — both messages persisted to the context (FR-016).

Failure branches (`agent-error`, `timeout`, `db-unavailable`) all end in a clear user-visible message (FR-007); no outcome is silently dropped.

## Relationships

- `conversations` 1—N `messages`.
- Adapters never touch the database directly; only the core relay and the context store use it.
- All components exchange data exclusively via the canonical internal message (see `contracts/message-format.md`).
