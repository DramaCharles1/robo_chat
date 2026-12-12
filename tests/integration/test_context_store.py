"""Integration tests for the PostgreSQL-backed context store (real database).

Run the database first: ``docker compose up -d``. Tests skip automatically
when PostgreSQL is not reachable.
"""

from __future__ import annotations

import os

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from robo_chat.context.postgres import PostgresContextStore, init_db, metadata
from robo_chat.core.message import Message
from robo_chat.ports.context import ContextUnavailableError

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://robo_chat:robo_chat@localhost:5432/robo_chat",
)


def _make_message(index: int, chat_id: str, role: str = "user") -> Message:
    return Message(
        correlation_id=f"corr-{chat_id}-{index}",
        chat_id=chat_id,
        role=role,
        text=f"msg {index}",
    )


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def db_engine() -> AsyncEngine:
    engine = create_async_engine(DATABASE_URL)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(metadata.drop_all)
        await init_db(engine)  # exercises the one-time initialization path
    except Exception as exc:  # pragma: no cover - environment-dependent
        pytest.skip(f"PostgreSQL not reachable ({exc}); start it with 'docker compose up -d'")
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(metadata.drop_all)
    await engine.dispose()


@pytest.fixture
def store(db_engine: AsyncEngine) -> PostgresContextStore:
    return PostgresContextStore(DATABASE_URL)


async def test_window_limit_applies_default_20(store):
    chat_id = "chat-window"
    await store.append(chat_id, [_make_message(i, chat_id) for i in range(25)])
    context = await store.get_context(chat_id)
    assert len(context) == 20
    # window contains the most recent 20, ordered oldest -> newest
    assert [m.text for m in context] == [f"msg {i}" for i in range(5, 25)]


async def test_custom_limit_applies(store):
    chat_id = "chat-limit"
    await store.append(chat_id, [_make_message(i, chat_id) for i in range(5)])
    context = await store.get_context(chat_id, limit=3)
    assert [m.text for m in context] == ["msg 2", "msg 3", "msg 4"]


async def test_order_preserved_within_chat(store):
    chat_id = "chat-order"
    await store.append(chat_id, [_make_message(i, chat_id) for i in range(3)])
    context = await store.get_context(chat_id)
    assert [m.text for m in context] == ["msg 0", "msg 1", "msg 2"]
    assert context[0].correlation_id == f"corr-{chat_id}-0"


async def test_cross_chat_isolation(store):
    await store.append("chat-a", [_make_message(i, "chat-a") for i in range(3)])
    await store.append("chat-b", [_make_message(i, "chat-b") for i in range(2)])
    context_a = await store.get_context("chat-a")
    context_b = await store.get_context("chat-b")
    assert {m.chat_id for m in context_a} == {"chat-a"}
    assert {m.chat_id for m in context_b} == {"chat-b"}
    assert len(context_a) == 3
    assert len(context_b) == 2


async def test_retention_is_indefinite(store):
    chat_id = "chat-retain"
    await store.append(chat_id, [_make_message(0, chat_id)])
    first = await store.get_context(chat_id)
    await store.append(chat_id, [_make_message(1, chat_id, role="agent")])
    second = await store.get_context(chat_id)
    assert len(first) == 1
    assert len(second) == 2
    assert second[0].text == "msg 0"


async def test_append_rejects_mismatched_chat_id(store):
    msg = _make_message(0, "chat-x")
    with pytest.raises(ValueError, match="chat_id"):
        await store.append("chat-y", [msg])


async def test_append_empty_is_noop(store):
    await store.append("chat-empty", [])
    assert await store.get_context("chat-empty") == []


async def test_limit_below_one_raises_value_error(store):
    with pytest.raises(ValueError, match="limit"):
        await store.get_context("chat-x", limit=0)


async def test_close_disposes_without_error(store):
    await store.close()


async def test_unavailable_database_raises_typed_error():
    unreachable = PostgresContextStore("postgresql+asyncpg://nobody:nothing@127.0.0.1:59999/nope")
    with pytest.raises(ContextUnavailableError):
        await unreachable.get_context("chat-1")
    msg = _make_message(0, "chat-1")
    with pytest.raises(ContextUnavailableError):
        await unreachable.append("chat-1", [msg])
