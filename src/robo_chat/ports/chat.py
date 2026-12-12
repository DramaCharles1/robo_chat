"""ChatAdapter boundary interface (contracts/chat-adapter.md).

All chat-platform-specific handling (transport, message format, user identity)
stays behind this interface so any chat application can be connected without
changing the core relay (FR-003).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Protocol, runtime_checkable

from robo_chat.core.message import Message

InboundHandler = Callable[[Message], Awaitable[None]]
"""Callback used by a chat adapter to deliver normalized inbound messages to the core."""


@runtime_checkable
class ChatAdapter(Protocol):
    """A chat application integration.

    Implementations normalize inbound platform messages into the canonical
    :class:`~robo_chat.core.message.Message` and hand them to the handler
    registered via :meth:`start`.
    """

    async def start(self, handler: InboundHandler) -> None:
        """Connect and begin receiving inbound messages."""
        ...

    async def stop(self) -> None:
        """Gracefully disconnect and stop receiving messages."""
        ...

    async def send_reply(self, chat_id: str, text: str) -> None:
        """Post an agent reply back to the originating conversation (FR-002)."""
        ...
