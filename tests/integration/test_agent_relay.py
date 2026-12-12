"""Integration test: core relay <-> agent adapter (FR-015, FR-008, SC-001)."""

from __future__ import annotations

import time

from tests.fakes import FakeAgentAdapter, FakeChatAdapter, FakeContextStore

from robo_chat.core.message import Message
from robo_chat.core.relay import Relay, RelayConfig


def _message(chat_id: str, text: str, correlation_id: str) -> Message:
    return Message(correlation_id=correlation_id, chat_id=chat_id, role="user", text=text)


async def test_agent_receives_context_first_and_current_message_last():
    chat = FakeChatAdapter()
    store = FakeContextStore(
        messages=[
            _message("chat-1", "history-1", "corr-h1"),
            _message("chat-1", "history-2", "corr-h2"),
        ]
    )
    agent = FakeAgentAdapter(reply="answer")
    relay = Relay(chat=chat, agent=agent, store=store, config=RelayConfig(context_window=5))

    await relay.handle_message(_message("chat-1", "current", "corr-1"))

    sent = agent.requests[0][0]
    assert [m.text for m in sent] == ["history-1", "history-2", "current"]
    assert chat.replies == [("chat-1", "answer")]


async def test_timeout_value_is_passed_to_agent_adapter():
    chat = FakeChatAdapter()
    agent = FakeAgentAdapter(reply="ok")
    relay = Relay(
        chat=chat,
        agent=agent,
        store=FakeContextStore(),
        config=RelayConfig(agent_timeout_seconds=7.5),
    )

    await relay.handle_message(_message("chat-1", "hi", "corr-1"))

    assert agent.requests[0][1] == 7.5


async def test_relay_overhead_stays_within_budget():
    """C3/SC-001: with an instant agent, relay overhead must stay under 1 second."""
    chat = FakeChatAdapter()
    agent = FakeAgentAdapter(reply="ok")
    relay = Relay(chat=chat, agent=agent, store=FakeContextStore(), config=RelayConfig())

    started = time.monotonic()
    await relay.handle_message(_message("chat-1", "hi", "corr-1"))
    elapsed = time.monotonic() - started

    assert elapsed < 1.0
    assert chat.replies == [("chat-1", "ok")]
