"""Command-line entry point (``robo-chat``).

Subcommands:

- ``run``: start the full relay (Slack → relay → DeepSeek) with the
  PostgreSQL context store.
- ``init-db``: create the database schema once (requires only
  ``DATABASE_URL``).
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

from sqlalchemy.ext.asyncio import create_async_engine

from robo_chat.adapters.agent.deepseek import DeepSeekAgentAdapter
from robo_chat.adapters.chat.slack import SlackChatAdapter
from robo_chat.config import Config, ConfigError, load_config
from robo_chat.context.postgres import PostgresContextStore, init_db
from robo_chat.core.relay import Relay, RelayConfig


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="robo-chat",
        description="Thin bridge between a chat application and an agent.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run", help="start the relay service")
    sub.add_parser("init-db", help="create the database schema (one-time)")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    args = build_parser().parse_args(argv)
    try:
        if args.command == "init-db":
            asyncio.run(_init_db())
        else:
            asyncio.run(_run(load_config()))
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


async def _init_db() -> None:
    """Create the database schema (requires only ``DATABASE_URL``)."""
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        raise ConfigError("Missing required environment variable: DATABASE_URL")
    engine = create_async_engine(database_url)
    try:
        await init_db(engine)
    finally:
        await engine.dispose()


async def _run(config: Config, stop_event: asyncio.Event | None = None) -> None:
    """Wire the reference adapters, the store, and the relay; run until stopped."""
    store = PostgresContextStore(config.database_url)
    agent = DeepSeekAgentAdapter(api_key=config.deepseek_api_key)
    chat = SlackChatAdapter(app_token=config.slack_app_token, bot_token=config.slack_bot_token)
    relay = Relay(
        chat=chat,
        agent=agent,
        store=store,
        config=RelayConfig(
            context_window=config.context_window,
            agent_timeout_seconds=config.agent_timeout_seconds,
        ),
    )
    stop = stop_event or asyncio.Event()
    await chat.start(relay.handle_message)
    try:
        await stop.wait()
    finally:
        await chat.stop()
        await store.close()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
