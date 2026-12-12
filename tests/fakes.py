"""Shared general-purpose fakes for relay test suites.

Deliberately vendor-independent: these fakes stand in for ANY chat
application, agent, or context store behind the boundary ports
(constitution IV). Reference adapters (Slack/DeepSeek) never appear here.
"""

from __future__ import annotations

import asyncio

from robo_chat.core.message import Message
from robo_chat.ports.context import ContextUnavailableError


class FakeChatAdapter:
    """Records replies and optionally fails delivery (chat-side outage)."""

    def __init__(self, fail_send: bool = False) -> None:
        self.handler = None
        self.replies: list[tuple[str, str]] = []
        self.fail_send = fail_send
        self.started = False
        self.stopped = False

    async def start(self, handler) -> None:
        self.handler = handler
        self.started = True

    async def stop(self) -> None:
        self.handler = None
        self.stopped = True

    async def send_reply(self, chat_id: str, text: str) -> None:
        if self.fail_send:
            raise RuntimeError("chat delivery failed")
        self.replies.append((chat_id, text))

    async def emit(self, message: Message) -> None:
        """Simulate an inbound user message arriving from the chat platform."""
        await self.handler(message)


class FakeAgentAdapter:
    """Records requests and returns a canned reply, error, or delay."""

    def __init__(
        self,
        reply: str = "fake reply",
        error: Exception | None = None,
        delay: float = 0.0,
    ) -> None:
        self.reply = reply
        self.error = error
        self.delay = delay
        self.requests: list[tuple[list[Message], float]] = []

    async def request(self, messages: list[Message], timeout_seconds: float) -> str:
        self.requests.append((list(messages), timeout_seconds))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error is not None:
            raise self.error
        return self.reply


class FakeContextStore:
    """In-memory store with failure injection and optional latency."""

    def __init__(
        self,
        messages: list[Message] | None = None,
        failures: int = 0,
        delay: float = 0.0,
    ) -> None:
        self.messages: list[Message] = list(messages or [])
        self.failures = failures
        self.delay = delay
        self.get_calls: list[tuple[str, int]] = []
        self.append_calls: list[tuple[str, list[Message]]] = []

    async def get_context(self, chat_id: str, limit: int = 20) -> list[Message]:
        self.get_calls.append((chat_id, limit))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.failures > 0:
            self.failures -= 1
            raise ContextUnavailableError("context database down")
        return [m for m in self.messages if m.chat_id == chat_id][-limit:]

    async def append(self, chat_id: str, messages: list[Message]) -> None:
        self.append_calls.append((chat_id, list(messages)))
        self.messages.extend(messages)
