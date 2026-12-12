"""Unit tests for end-to-end traceability (FR-009, SC-004, SC-006).

Every relay round trip must emit structured records for both legs sharing one
correlation id, for every outcome — and no record may contain secrets or
personal message content.
"""

from __future__ import annotations

import json
import logging
from io import StringIO

import pytest
from tests.fakes import FakeAgentAdapter, FakeChatAdapter, FakeContextStore

from robo_chat.core.message import Message
from robo_chat.core.observability import JsonFormatter
from robo_chat.core.relay import Relay, RelayConfig
from robo_chat.ports.agent import AgentError, AgentTimeoutError


def _capture() -> tuple[logging.Logger, StringIO]:
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger(f"trace-{id(stream)}")
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger, stream


def _records(stream: StringIO) -> list[dict]:
    return [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]


def _message(chat_id: str, text: str, correlation_id: str) -> Message:
    return Message(correlation_id=correlation_id, chat_id=chat_id, role="user", text=text)


def _run(agent, store, logger) -> Relay:
    return Relay(
        chat=FakeChatAdapter(),
        agent=agent,
        store=store,
        config=RelayConfig(db_retry_delay_seconds=0.01),
        logger=logger,
    )


def _assert_trace_shape(records: list[dict], correlation_id: str) -> None:
    assert len(records) == 2, f"expected exactly 2 records, got {records}"
    for record in records:
        assert record["correlation_id"] == correlation_id
        assert record["direction"] in {"to-agent", "to-chat"}
        assert "outcome" in record
    assert records[0]["direction"] == "to-agent"
    assert records[0]["outcome"] == "started"
    assert records[1]["direction"] == "to-chat"


async def test_success_round_trip_traces_both_legs():
    logger, stream = _capture()
    relay = _run(FakeAgentAdapter(reply="ok"), FakeContextStore(), logger)

    await relay.handle_message(_message("chat-1", "hi", "corr-t1"))

    records = _records(stream)
    _assert_trace_shape(records, "corr-t1")
    assert records[1]["outcome"] == "success"


@pytest.mark.parametrize(
    ("agent_error", "expected_outcome"),
    [
        (AgentTimeoutError("slow"), "timeout"),
        (AgentError("boom"), "agent-error"),
    ],
)
async def test_agent_failure_outcomes_are_traced(agent_error, expected_outcome):
    logger, stream = _capture()
    relay = _run(FakeAgentAdapter(error=agent_error), FakeContextStore(), logger)

    await relay.handle_message(_message("chat-1", "hi", "corr-t2"))

    records = _records(stream)
    _assert_trace_shape(records, "corr-t2")
    assert records[1]["outcome"] == expected_outcome


async def test_db_unavailable_outcome_is_traced():
    logger, stream = _capture()
    store = FakeContextStore(failures=99)
    relay = _run(FakeAgentAdapter(), store, logger)

    await relay.handle_message(_message("chat-1", "hi", "corr-t3"))

    records = _records(stream)
    _assert_trace_shape(records, "corr-t3")
    assert records[1]["outcome"] == "db-unavailable"


async def test_chat_delivery_failure_is_traced_with_error_type():
    logger, stream = _capture()
    chat = FakeChatAdapter(fail_send=True)
    relay = Relay(
        chat=chat,
        agent=FakeAgentAdapter(reply="ok"),
        store=FakeContextStore(),
        config=RelayConfig(),
        logger=logger,
    )

    with pytest.raises(RuntimeError):
        await relay.handle_message(_message("chat-1", "hi", "corr-t4"))

    records = _records(stream)
    _assert_trace_shape(records, "corr-t4")
    assert records[1]["outcome"] == "chat-error"
    assert records[1]["error_type"] == "RuntimeError"


async def test_no_record_contains_secrets_or_message_content():
    """SC-006: even when message text contains personal data, logs stay clean."""
    logger, stream = _capture()
    relay = _run(FakeAgentAdapter(reply="ok"), FakeContextStore(), logger)

    await relay.handle_message(_message("chat-1", "reach me at alice@example.com", "corr-t5"))

    raw = stream.getvalue()
    assert "alice@example.com" not in raw
    assert "xoxb" not in raw
    assert "sk-" not in raw
    for record in _records(stream):
        assert "text" not in record
        assert "content" not in record


async def test_concurrent_round_trips_have_distinct_correlation_ids():
    import asyncio

    logger, stream = _capture()
    relay = _run(FakeAgentAdapter(reply="ok"), FakeContextStore(), logger)

    await asyncio.gather(
        relay.handle_message(_message("chat-a", "a", "corr-a")),
        relay.handle_message(_message("chat-b", "b", "corr-b")),
    )

    records = _records(stream)
    ids = {r["correlation_id"] for r in records}
    assert ids == {"corr-a", "corr-b"}
    # each correlation id appears exactly twice (both legs)
    assert sorted(r["correlation_id"] for r in records) == ["corr-a", "corr-a", "corr-b", "corr-b"]
