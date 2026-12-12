"""Unit tests for the CLI entry point (robo-chat run / init-db)."""

from __future__ import annotations

import asyncio

import robo_chat.cli as cli
from robo_chat.config import Config


def _config(**overrides) -> Config:
    values = {
        "slack_app_token": "xapp-1",
        "slack_bot_token": "xoxb-1",
        "deepseek_api_key": "sk-1",
        "database_url": "postgresql+asyncpg://u:p@localhost/db",
        "context_window": 20,
        "agent_timeout_seconds": 60.0,
        "max_message_length": 4000,
    }
    values.update(overrides)
    return Config(**values)


def test_parser_has_run_and_init_db_commands():
    parser = cli.build_parser()
    assert parser.parse_args(["run"]) is not None
    assert parser.parse_args(["init-db"]) is not None


def test_main_init_db_without_database_url_fails(monkeypatch, capsys):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert cli.main(["init-db"]) == 1
    assert "DATABASE_URL" in capsys.readouterr().err


def test_main_init_db_creates_schema(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")

    class FakeEngine:
        async def dispose(self) -> None:
            pass

    calls: list[str] = []
    monkeypatch.setattr(cli, "create_async_engine", lambda url: FakeEngine())

    async def fake_init_db(engine) -> None:
        calls.append("init")

    monkeypatch.setattr(cli, "init_db", fake_init_db)
    assert cli.main(["init-db"]) == 0
    assert calls == ["init"]


async def test_run_wires_adapters_and_stops_gracefully(monkeypatch):
    class FakeChat:
        def __init__(self, **kwargs) -> None:
            self.handler = None
            self.stopped = False

        async def start(self, handler) -> None:
            self.handler = handler

        async def stop(self) -> None:
            self.stopped = True

    class FakeStore:
        def __init__(self, database_url: str) -> None:
            self.closed = False

        async def close(self) -> None:
            self.closed = True

    class FakeRelay:
        def __init__(self, **kwargs) -> None:
            self.handle_message = object()

    chat = FakeChat()
    store = FakeStore("x")
    monkeypatch.setattr(cli, "SlackChatAdapter", lambda **kwargs: chat)
    monkeypatch.setattr(cli, "DeepSeekAgentAdapter", lambda api_key=None: object())
    monkeypatch.setattr(cli, "PostgresContextStore", lambda database_url: store)
    monkeypatch.setattr(cli, "Relay", FakeRelay)
    monkeypatch.setattr(cli, "RelayConfig", lambda **kwargs: object())

    stop_event = asyncio.Event()
    stop_event.set()  # run() returns immediately after wiring
    await cli._run(_config(), stop_event)

    assert chat.handler is not None
    assert chat.stopped
    assert store.closed


def test_main_run_command_wires_and_runs(monkeypatch):
    async def fake_run(config, stop_event=None):
        pass

    monkeypatch.setattr(cli, "load_config", lambda: _config())
    monkeypatch.setattr(cli, "_run", fake_run)
    assert cli.main(["run"]) == 0
