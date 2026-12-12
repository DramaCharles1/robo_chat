# Contract: Agent Adapter

**Status**: v1 | **Owner**: each agent adapter implementation | **Consumer**: core relay

## Purpose

Isolates all agent-specific invocation and response handling so any agent can be connected without changing the core (FR-004).

## Interface (async)

```text
request(messages: list[Message], timeout_seconds: float) -> str
```

- `messages` is the canonical `Message` list (see `contracts/message-format.md`): the stored context window first, the current user message last (FR-015/FR-018).
- Returns the agent's reply text.
- Raises a typed error on failure (`AgentError`) or timeout (`AgentTimeoutError`); the core converts these into a clear user-visible message (FR-007/FR-008).

## Obligations

- All agent-specific request/response mapping stays inside the adapter (FR-004).
- The request timeout is enforced by the adapter (FR-008).
- No secrets, tokens, or personal message content may appear in logs (FR-010).
- Swappable without core changes: replacing the agent requires changes only inside the adapter and its configuration (SC-003).

## Reference implementation: DeepSeek (v1)

- **Endpoint**: `POST https://api.deepseek.com/chat/completions` (OpenAI-compatible).
- **Auth**: header `Authorization: Bearer <DEEPSEEK_API_KEY>` (from environment, never hard-coded).
- **Request body**: `{"model": "deepseek-flash", "messages": [{"role": ..., "content": ...}, ...], "stream": false}`.
- **Reply**: read from `choices[0].message.content`.
- **v1 constraint**: a single non-streaming call per relay round trip.

The DeepSeek adapter is a reference implementation; the core and the test suite depend only on the interface above.
