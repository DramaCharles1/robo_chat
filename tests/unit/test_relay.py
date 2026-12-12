"""Unit tests for relay orchestration (FR-001, FR-002, FR-007, FR-008, FR-015, FR-016, FR-019)."""

from __future__ import annotations

import asyncio
import json
import logging
from io import StringIO

import pytest
from tests.fakes import FakeAgentAdapter, FakeChatAdapter, FakeContextStore

from robo_chat.core.message import MAX_MESSAGE_LENGTH, Message
from robo_chat.core.observability import JsonFormatter
from robo_chat.core.relay import (
    DB_FAILURE_MESSAGE,
    GENERIC_FAILURE_MESSAGE,
    TIMEOUT_MESSAGE,
    Relay,
    RelayConfig,
)
from robo_chat.ports.agent import AgentError, AgentTimeoutError


def _capture() -> tuple[logging.Logger, StringIO]:
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger(f"relay-test-{id(stream)}")
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger, stream


def _message(chat_id: str, text: str, correlation_id: str) -> Message:
    return Message(correlation_id=correlation_id, chat_id=chat_id, role="user", text=text)


def _records(stream: StringIO) -> list[dict]:
    return [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]


def _relay(chat, agent, store, logger, **config_overrides) -> Relay:
    return Relay(
        chat=chat,
        agent=agent,
        store=store,
        config=RelayConfig(**config_overrides),
        logger=logger,
    )


async def test_successful_exchange_delivers_and_stores():
    chat = FakeChatAdapter()
    logger, stream = _capture()
    store = FakeContextStore()
    agent = FakeAgentAdapter(reply="the answer")
    relay = _relay(chat, agent, store, logger)

    await relay.handle_message(_message("chat-1", "hello?", "corr-1"))

    assert chat.replies == [("chat-1", "the answer")]
    assert [m.text for m in agent.requests[0][0]] == ["hello?"]
    stored = store.append_calls[0][1]
    assert [m.role for m in stored] == ["user", "agent"]
    assert stored[0].text == "hello?"
    assert stored[1].text == "the answer"
    assert [r["outcome"] for r in _records(stream)] == ["started", "success"]


async def test_context_window_and_current_message_sent_to_agent():
    chat = FakeChatAdapter()
    logger, _ = _capture()
    history = [
        _message("chat-1", "earlier 1", "corr-old-1"),
        _message("chat-1", "earlier 2", "corr-old-2"),
    ]
    store = FakeContextStore(messages=history)
    agent = FakeAgentAdapter()
    relay = _relay(chat, agent, store, logger, context_window=2)

    await relay.handle_message(_message("chat-1", "now", "corr-1"))

    sent = agent.requests[0][0]
    assert [m.text for m in sent] == ["earlier 1", "earlier 2", "now"]
    assert store.get_calls == [("chat-1", 2)]


async def test_agent_timeout_produces_user_message():
    chat = FakeChatAdapter()
    logger, stream = _capture()
    agent = FakeAgentAdapter(error=AgentTimeoutError("too slow"))
    relay = _relay(chat, agent, FakeContextStore(), logger)

    await relay.handle_message(_message("chat-1", "hi", "corr-1"))

    assert chat.replies == [("chat-1", TIMEOUT_MESSAGE)]
    assert [r["outcome"] for r in _records(stream)] == ["started", "timeout"]


async def test_slow_agent_hits_deadline():
    chat = FakeChatAdapter()
    logger, stream = _capture()
    agent = FakeAgentAdapter(delay=0.2)
    relay = _relay(chat, agent, FakeContextStore(), logger, agent_timeout_seconds=0.05)

    await relay.handle_message(_message("chat-1", "hi", "corr-1"))

    assert chat.replies == [("chat-1", TIMEOUT_MESSAGE)]
    assert _records(stream)[-1]["outcome"] == "timeout"


async def test_agent_error_produces_user_message():
    chat = FakeChatAdapter()
    logger, stream = _capture()
    agent = FakeAgentAdapter(error=AgentError("boom"))
    relay = _relay(chat, agent, FakeContextStore(), logger)

    await relay.handle_message(_message("chat-1", "hi", "corr-1"))

    assert chat.replies == [("chat-1", GENERIC_FAILURE_MESSAGE)]
    assert _records(stream)[-1]["outcome"] == "agent-error"


async def test_empty_agent_reply_treated_as_agent_error():
    chat = FakeChatAdapter()
    logger, stream = _capture()
    agent = FakeAgentAdapter(reply="   ")
    relay = _relay(chat, agent, FakeContextStore(), logger)

    await relay.handle_message(_message("chat-1", "hi", "corr-1"))

    assert chat.replies == [("chat-1", GENERIC_FAILURE_MESSAGE)]
    assert _records(stream)[-1]["outcome"] == "agent-error"


async def test_oversized_agent_reply_is_truncated_gracefully():
    chat = FakeChatAdapter()
    logger, _ = _capture()
    agent = FakeAgentAdapter(reply="x" * (MAX_MESSAGE_LENGTH + 500))
    relay = _relay(chat, agent, FakeContextStore(), logger)

    await relay.handle_message(_message("chat-1", "hi", "corr-1"))

    assert len(chat.replies[0][1]) == MAX_MESSAGE_LENGTH


async def test_db_unavailable_retries_then_fails_clearly():
    chat = FakeChatAdapter()
    logger, stream = _capture()
    store = FakeContextStore(failures=99)
    agent = FakeAgentAdapter()
    relay = _relay(chat, agent, store, logger, db_retry_attempts=3, db_retry_delay_seconds=0.01)

    await relay.handle_message(_message("chat-1", "hi", "corr-1"))

    assert store.get_calls == [("chat-1", 20)] * 3  # three attempts
    assert agent.requests == []  # message never sent to the agent (FR-019)
    assert chat.replies == [("chat-1", DB_FAILURE_MESSAGE)]
    assert _records(stream)[-1]["outcome"] == "db-unavailable"


async def test_db_recovers_after_transient_failure():
    chat = FakeChatAdapter()
    logger, stream = _capture()
    store = FakeContextStore(failures=1, messages=[_message("chat-1", "hist", "corr-h")])
    agent = FakeAgentAdapter(reply="ok")
    relay = _relay(chat, agent, store, logger, db_retry_delay_seconds=0.01)

    await relay.handle_message(_message("chat-1", "hi", "corr-1"))

    assert len(store.get_calls) == 2
    assert [m.text for m in agent.requests[0][0]] == ["hist", "hi"]
    assert _records(stream)[-1]["outcome"] == "success"


async def test_chat_delivery_failure_is_surfaced_not_swallowed():
    chat = FakeChatAdapter(fail_send=True)
    logger, stream = _capture()
    agent = FakeAgentAdapter(reply="ok")
    relay = _relay(chat, agent, FakeContextStore(), logger)

    with pytest.raises(RuntimeError, match="chat delivery failed"):
        await relay.handle_message(_message("chat-1", "hi", "corr-1"))

    assert [r["outcome"] for r in _records(stream)] == ["started", "chat-error"]


async def test_reply_routed_to_originating_chat_only():
    chat = FakeChatAdapter()
    logger, _ = _capture()
    agent = FakeAgentAdapter(reply="ok")
    relay = _relay(chat, agent, FakeContextStore(), logger)

    await relay.handle_message(_message("chat-a", "hi", "corr-a"))

    assert [chat_id for chat_id, _ in chat.replies] == ["chat-a"]


async def test_concurrent_conversations_do_not_cross_talk():
    """C1: interleaved conversations must route replies and contexts independently (FR-012)."""
    logger, _ = _capture()
    chat = FakeChatAdapter()
    store = FakeContextStore(delay=0.01)  # force interleaving
    agent = FakeAgentAdapter(reply="ok")
    relay = _relay(chat, agent, store, logger)

    async def run(chat_id: str) -> None:
        await relay.handle_message(_message(chat_id, f"msg-{chat_id}", f"corr-{chat_id}"))

    await asyncio.gather(run("chat-a"), run("chat-b"), run("chat-a"), run("chat-b"))

    replies = dict(chat.replies)
    assert replies["chat-a"] == "ok"
    assert replies["chat-b"] == "ok"
    for sent, _ in agent.requests:
        assert {m.chat_id for m in sent} == {sent[0].chat_id}


async def test_append_db_failure_after_delivery_is_logged():
    from robo_chat.ports.context import ContextUnavailableError

    class FailingAppendStore(FakeContextStore):
        async def append(self, chat_id, messages):
            raise ContextUnavailableError("disk full")

    chat = FakeChatAdapter()
    logger, stream = _capture()
    relay = _relay(chat, FakeAgentAdapter(reply="ok"), FailingAppendStore(), logger)

    await relay.handle_message(_message("chat-1", "hi", "corr-1"))

    assert chat.replies == [("chat-1", "ok")]  # reply still delivered
    assert _records(stream)[-1]["outcome"] == "db-unavailable"
