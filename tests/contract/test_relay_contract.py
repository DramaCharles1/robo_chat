"""Contract test for the relay: the core never touches vendor SDKs (FR-003/FR-004)."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.fakes import FakeAgentAdapter, FakeChatAdapter, FakeContextStore

from robo_chat.core.relay import Relay, RelayConfig

RELAY_SOURCE = Path(__file__).resolve().parents[2] / "src" / "robo_chat" / "core" / "relay.py"


def test_relay_source_contains_no_vendor_imports():
    """The relay interacts with the world only through the three ports (T013 core rule)."""
    source = RELAY_SOURCE.read_text()
    assert "slack_sdk" not in source
    assert "slack" not in source
    assert "httpx" not in source
    assert "deepseek" not in source


def test_relay_accepts_conforming_port_implementations():
    relay = Relay(
        chat=FakeChatAdapter(),
        agent=FakeAgentAdapter(),
        store=FakeContextStore(),
    )
    assert isinstance(relay, Relay)


def test_relay_rejects_non_conforming_chat():
    class BrokenChat:
        async def stop(self) -> None: ...

    with pytest.raises(TypeError):
        Relay(chat=BrokenChat(), agent=FakeAgentAdapter(), store=FakeContextStore())


def test_relay_rejects_non_conforming_agent():
    class BrokenAgent:
        async def stop(self) -> None: ...

    with pytest.raises(TypeError):
        Relay(chat=FakeChatAdapter(), agent=BrokenAgent(), store=FakeContextStore())


def test_relay_rejects_non_conforming_store():
    class BrokenStore:
        async def get_context(self, chat_id: str) -> list:
            return []

    with pytest.raises(TypeError):
        Relay(chat=FakeChatAdapter(), agent=FakeAgentAdapter(), store=BrokenStore())


def test_relay_config_validates_window():
    with pytest.raises(ValueError):
        RelayConfig(context_window=0)


def test_relay_config_validates_timeout():
    with pytest.raises(ValueError):
        RelayConfig(agent_timeout_seconds=0)


def test_relay_config_validates_retry_attempts():
    with pytest.raises(ValueError):
        RelayConfig(db_retry_attempts=0)


def test_relay_config_validates_retry_delay():
    with pytest.raises(ValueError):
        RelayConfig(db_retry_delay_seconds=-1)


def test_relay_config_defaults():
    config = RelayConfig()
    assert config.context_window == 20
    assert config.agent_timeout_seconds == 60.0
    assert config.db_retry_attempts == 3
