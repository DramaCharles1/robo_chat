# Contract: Chat Adapter

**Status**: v1 | **Owner**: each chat adapter implementation | **Consumer**: core relay

## Purpose

Isolates all chat-platform specifics (transport, message format, user identity) so any chat application can be connected without changing the core (FR-003).

## Interface (async)

```text
start() -> None                       # connect and begin receiving inbound messages
stop() -> None                        # graceful shutdown
send_reply(chat_id: str, text: str)   # post an agent reply back to the originating conversation (FR-002)
```

Inbound delivery: the adapter converts inbound platform messages into the canonical `Message` (see `contracts/message-format.md`) and hands them to the core relay through an injected callback/handler. The core never imports platform SDKs.

## Obligations

- All platform-specific format, transport, and identity handling stays inside the adapter (FR-003).
- Inbound messages are validated at the boundary (FR-006); empty or malformed messages are rejected with clear feedback while the adapter keeps running.
- Failures are surfaced to the user, never silently dropped (FR-007).
- Swappable without core changes: replacing the chat adapter requires changes only inside the adapter and its configuration (SC-002).

## Reference implementation: Slack (v1)

- **Connectivity**: Socket Mode over WebSocket — no public HTTP endpoint required.
- **Tokens**: `SLACK_APP_TOKEN` (app-level token, scope `connections:write`) for the socket; `SLACK_BOT_TOKEN` (bot token, scopes `chat:write`, `im:history`, `im:read`) for reading and replying in direct messages.
- **Events**: subscribes to the bot event `message.im` — 1:1 direct messages only, matching the v1 scope (group chats deferred).
- **Reply path**: `chat.postMessage` to the originating DM channel.
- **`chat_id` mapping**: the Slack channel id of the direct message.

The Slack adapter is a reference implementation; the core and the test suite depend only on the interface above.
