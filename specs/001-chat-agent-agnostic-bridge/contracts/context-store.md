# Contract: Context Store

**Status**: v1 | **Owner**: context store implementations | **Consumer**: core relay

## Purpose

Persists conversation context per chat, keyed by the chat identifier (FR-014), and serves the context window to the agent (FR-015/FR-018).

## Interface (async)

```text
get_context(chat_id: str, limit: int = 20) -> list[Message]
    # most recent `limit` messages for the chat, ordered oldest → newest

append(chat_id: str, messages: list[Message]) -> None
    # persist messages after each exchange (FR-016)
```

## Obligations

- Strict per-chat isolation: results contain only the requested `chat_id`'s messages (FR-017, SC-007).
- Order preservation within a chat (FR-013).
- Window limit applied by the store (default 20, configurable — FR-018).
- Unavailable store: the error is propagated (the core retries briefly, then surfaces a clear user-visible failure — FR-019); never a silent stateless fallback.
- Retention: indefinite in v1; no automatic deletion (FR-020).

## Reference implementation: PostgreSQL

- Tables `conversations` and `messages` per `data-model.md`.
- Window query: most recent N rows for `chat_id`, ordered by insertion id.
- `DATABASE_URL` supplied from environment; provisioned via Docker Compose (database-only containerization).
