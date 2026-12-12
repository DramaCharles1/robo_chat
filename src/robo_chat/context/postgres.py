"""PostgreSQL-backed conversation context store (contracts/context-store.md).

Schema per ``data-model.md``:

- ``conversations``: one row per chat, keyed by the unique ``chat_id``.
- ``messages``: append-only history; ordered by ``(chat_id, id)``; the window
  query returns the most recent N messages for a chat.
"""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Index,
    MetaData,
    String,
    Table,
    Text,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from robo_chat.core.message import Message
from robo_chat.ports.context import ContextStore, ContextUnavailableError

metadata = MetaData()

conversations = Table(
    "conversations",
    metadata,
    Column("chat_id", String, primary_key=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

messages = Table(
    "messages",
    metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=True),
    Column("chat_id", String, ForeignKey("conversations.chat_id"), nullable=False),
    Column("correlation_id", String, nullable=False),
    Column("role", String, nullable=False),
    Column("content", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

Index("ix_messages_chat_id", messages.c.chat_id)


async def init_db(engine: AsyncEngine) -> None:
    """Create the database schema if it does not exist (one-time initialization)."""
    async with engine.begin() as conn:
        await conn.run_sync(metadata.create_all)


class PostgresContextStore(ContextStore):
    """Persists conversation context in PostgreSQL, keyed by chat identifier.

    Args:
        database_url: SQLAlchemy async connection string (e.g.
            ``postgresql+asyncpg://user:pass@host:5432/db``).
    """

    def __init__(self, database_url: str) -> None:
        self._engine: AsyncEngine = create_async_engine(database_url)

    async def get_context(self, chat_id: str, limit: int = 20) -> list[Message]:
        """Return the most recent ``limit`` messages for ``chat_id``, oldest first.

        Serves the context window that accompanies each agent request (FR-015/FR-018).
        """
        if limit < 1:
            raise ValueError("limit must be >= 1")
        try:
            async with self._engine.connect() as conn:
                result = await conn.execute(
                    select(messages)
                    .where(messages.c.chat_id == chat_id)
                    .order_by(messages.c.id.desc())
                    .limit(limit)
                )
                rows = result.fetchall()
        except Exception as exc:
            raise ContextUnavailableError(f"context database unavailable: {exc}") from exc
        # Rows are newest-first; return oldest -> newest (FR-013).
        return [
            Message(
                correlation_id=row.correlation_id,
                chat_id=row.chat_id,
                role=row.role,
                text=row.content,
                timestamp=row.created_at,
            )
            for row in reversed(rows)
        ]

    async def append(self, chat_id: str, messages_to_store: list[Message]) -> None:
        """Persist ``messages_to_store`` for ``chat_id`` after each exchange (FR-016)."""
        if not messages_to_store:
            return
        mismatched = [m.chat_id for m in messages_to_store if m.chat_id != chat_id]
        if mismatched:
            raise ValueError(
                f"message chat_id does not match target chat: {mismatched!r} (FR-017 isolation)"
            )
        try:
            async with self._engine.begin() as conn:
                upsert = (
                    pg_insert(conversations)
                    .values(chat_id=chat_id)
                    .on_conflict_do_update(
                        index_elements=[conversations.c.chat_id],
                        set_={"updated_at": func.now()},
                    )
                )
                await conn.execute(upsert)
                await conn.execute(
                    messages.insert(),
                    [
                        {
                            "chat_id": m.chat_id,
                            "correlation_id": m.correlation_id,
                            "role": m.role,
                            "content": m.text,
                        }
                        for m in messages_to_store
                    ],
                )
        except Exception as exc:
            raise ContextUnavailableError(f"context database unavailable: {exc}") from exc

    async def close(self) -> None:
        """Release the underlying connection pool."""
        await self._engine.dispose()
