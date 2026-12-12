"""End-to-end test: full relay loop with test doubles + real database (constitution IV)."""

from __future__ import annotations

import json
import logging
import os
from io import StringIO

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from tests.fakes import FakeAgentAdapter, FakeChatAdapter

from robo_chat.context.postgres import PostgresContextStore, init_db, metadata
from robo_chat.core.message import Message
from robo_chat.core.observability import JsonFormatter
from robo_chat.core.relay import Relay, RelayConfig

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://robo_chat:robo_chat@localhost:5432/robo_chat",
)


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def db_engine() -> AsyncEngine:
    engine = create_async_engine(DATABASE_URL)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(metadata.drop_all)
        await init_db(engine)
    except Exception as exc:  # pragma: no cover - environment-dependent
        pytest.skip(f"PostgreSQL not reachable ({exc}); start it with 'docker compose up -d'")
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(metadata.drop_all)
    await engine.dispose()


def _capture() -> tuple[logging.Logger, StringIO]:
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger(f"e2e-{id(stream)}")
    logger.handlers = [handler]
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger, stream


async def test_full_flow_round_trip_with_real_database(db_engine):
    chat = FakeChatAdapter()
    agent = FakeAgentAdapter(reply="greetings back")
    store = PostgresContextStore(DATABASE_URL)
    logger, stream = _capture()
    relay = Relay(chat=chat, agent=agent, store=store, config=RelayConfig(), logger=logger)
    await chat.start(relay.handle_message)

    message = Message(
        correlation_id="corr-e2e-1",
        chat_id="chat-e2e",
        role="user",
        text="hello",
    )
    await chat.emit(message)

    # Reply routed back to the originating conversation (FR-002)
    assert chat.replies == [("chat-e2e", "greetings back")]

    # Both legs share one correlation id with direction and outcome (FR-009)
    records = [json.loads(line) for line in stream.getvalue().splitlines()]
    for record in records:
        assert record["correlation_id"] == "corr-e2e-1"
    assert records[0]["direction"] == "to-agent"
    assert records[0]["outcome"] == "started"
    assert records[-1]["direction"] == "to-chat"
    assert records[-1]["outcome"] == "success"

    # Conversation context updated in the real database (FR-014/FR-016)
    context = await store.get_context("chat-e2e")
    assert [m.role for m in context] == ["user", "agent"]
    assert [m.text for m in context] == ["hello", "greetings back"]

    await chat.stop()
    await store.close()


async def test_e2e_conversations_are_isolated(db_engine):
    chat = FakeChatAdapter()
    store = PostgresContextStore(DATABASE_URL)
    relay = Relay(
        chat=chat,
        agent=FakeAgentAdapter(reply="ok"),
        store=store,
        config=RelayConfig(),
    )
    await chat.start(relay.handle_message)

    await chat.emit(Message(correlation_id="c-a", chat_id="iso-a", role="user", text="from a"))
    await chat.emit(Message(correlation_id="c-b", chat_id="iso-b", role="user", text="from b"))

    context_a = await store.get_context("iso-a")
    context_b = await store.get_context("iso-b")
    assert {m.chat_id for m in context_a} == {"iso-a"}
    assert {m.chat_id for m in context_b} == {"iso-b"}
    assert [m.text for m in context_a] == ["from a", "ok"]

    await chat.stop()
    await store.close()
