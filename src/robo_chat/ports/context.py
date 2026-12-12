"""ContextStore boundary interface (contracts/context-store.md).

Persists conversation context per chat, keyed by the chat identifier, and
serves the context window that accompanies each agent request.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from robo_chat.core.message import Message


class ContextStoreError(Exception):
    """Base error raised by context store implementations."""


class ContextUnavailableError(ContextStoreError):
    """Raised when the context database cannot be reached (FR-019)."""


@runtime_checkable
class ContextStore(Protocol):
    """Persistence for per-chat conversation context."""

    async def get_context(self, chat_id: str, limit: int = 20) -> list[Message]:
        """Return the most recent ``limit`` messages for ``chat_id``, oldest first.

        Raises:
            ContextUnavailableError: When the database cannot be reached.
        """
        ...

    async def append(self, chat_id: str, messages: list[Message]) -> None:
        """Persist ``messages`` for ``chat_id`` (FR-016).

        Raises:
            ContextUnavailableError: When the database cannot be reached.
        """
        ...
