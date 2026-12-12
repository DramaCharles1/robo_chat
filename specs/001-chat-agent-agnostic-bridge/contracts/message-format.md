# Contract: Internal Message Format

**Status**: v1 | **Owner**: core relay | **Consumers**: chat adapters, agent adapters, context store

## Purpose

Single internal representation at every boundary (FR-005) so no platform-specific format leaks into the core relay.

## Shape

| Field | Type | Required | Notes |
|-------|------|----------|-------|
| `correlation_id` | string | yes | unique per relay round trip; ties both legs together in logs (FR-009) |
| `chat_id` | string | yes | identifies the conversation; the context-store key (FR-014/FR-017) |
| `role` | `"user"` \| `"agent"` | yes | who produced the message |
| `text` | string | yes | non-empty after trimming |
| `timestamp` | datetime (UTC) | yes | when the message was received |

## Validation (applied at every boundary — FR-006)

- `text` must be non-empty after trimming; empty or malformed inbound messages are rejected with clear feedback and the system keeps running.
- `role` must be exactly `user` or `agent`.
- `chat_id` must be non-empty.
- `text` longer than a configurable maximum (default 4000 characters) is rejected gracefully — never crashes the relay or the chat connection.

## Ordering

Message order within a chat is preserved by the context store (`(chat_id, id)` insertion order — FR-013). Adapters must not reorder messages they emit or consume.
