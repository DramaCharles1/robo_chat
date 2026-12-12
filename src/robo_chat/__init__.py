"""robo_chat — a thin, agnostic bridge between a chat application and an agent.

The package relays 1:1 text messages between a connected chat application
(reference adapter: Slack) and an agent (reference adapter: DeepSeek), while
persisting per-chat conversation context in PostgreSQL. All chat-specific and
agent-specific handling is confined to adapters behind the interfaces in
:mod:`robo_chat.ports`; the core relay logic is platform-agnostic.

Package layout:

- ``robo_chat.core``: canonical message model, relay orchestration, observability.
- ``robo_chat.ports``: boundary interfaces (ChatAdapter, AgentAdapter, ContextStore).
- ``robo_chat.adapters``: reference chat/agent adapter implementations.
- ``robo_chat.context``: database-backed conversation context store.
"""

__version__ = "0.1.0"
