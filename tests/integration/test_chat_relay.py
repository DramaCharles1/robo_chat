"""Integration test: chat adapter <-> core relay (FR-001, FR-002)."""

from __future__ import annotations

import asyncio

from tests.fakes import FakeAgentAdapter, FakeChatAdapter, FakeContextStore

from robo_chat.core.message import Message
from robo_chat.core.relay import Relay, RelayConfig


def _message(chat_id: str, text: str, correlation_id: str) -> Message:
    return Message(correlation_id=correlation_id, chat_id=chat_id, role="user", text=text)


async def test_inbound_message_reaches_relay_and_reply_returns():
    chat = FakeChatAdapter()
    relay = Relay(
        chat=chat,
        agent=FakeAgentAdapter(reply="pong"),
        store=FakeContextStore(),
        config=RelayConfig(),
    )
    await chat.start(relay.handle_message)

    await chat.emit(_message("chat-1", "ping", "corr-1"))

    assert chat.replies == [("chat-1", "pong")]


async def test_reply_goes_to_correct_chat_for_multiple_messages():
    chat = FakeChatAdapter()
    relay = Relay(
        chat=chat,
        agent=FakeAgentAdapter(reply="pong"),
        store=FakeContextStore(),
        config=RelayConfig(),
    )
    await chat.start(relay.handle_message)

    await chat.emit(_message("chat-1", "ping-1", "corr-1"))
    await chat.emit(_message("chat-2", "ping-2", "corr-2"))

    assert chat.replies == [("chat-1", "pong"), ("chat-2", "pong")]


async def test_interleaved_chats_never_cross_talk():
    """C1: concurrent inbound messages from different chats stay isolated (FR-012)."""
    chat = FakeChatAdapter()
    store = FakeContextStore(delay=0.01)
    agent = FakeAgentAdapter()
    relay = Relay(chat=chat, agent=agent, store=store, config=RelayConfig())
    await chat.start(relay.handle_message)

    async def send(chat_id: str) -> None:
        await chat.emit(_message(chat_id, f"from-{chat_id}", f"corr-{chat_id}"))

    await asyncio.gather(send("chat-a"), send("chat-b"))

    by_chat: dict[str, list[str]] = {}
    for chat_id, text in chat.replies:
        by_chat.setdefault(chat_id, []).append(text)
    assert by_chat["chat-a"] == ["fake reply"]
    assert by_chat["chat-b"] == ["fake reply"]
    for sent, _ in agent.requests:
        assert len({m.chat_id for m in sent}) == 1
