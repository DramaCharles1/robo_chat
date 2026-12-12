"""Unit tests for environment configuration (FR-011)."""

from __future__ import annotations

import pytest

from robo_chat.config import Config, ConfigError, load_config


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """Remove all robo_chat variables so every test starts from a clean environment."""
    for name in (
        "SLACK_APP_TOKEN",
        "SLACK_BOT_TOKEN",
        "DEEPSEEK_API_KEY",
        "DATABASE_URL",
        "CONTEXT_WINDOW",
        "AGENT_TIMEOUT_SECONDS",
        "MAX_MESSAGE_LENGTH",
    ):
        monkeypatch.delenv(name, raising=False)


def _set_required(monkeypatch):
    monkeypatch.setenv("SLACK_APP_TOKEN", "xapp-1-test")
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-2-test")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-3-test")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")


def test_load_config_with_required_values(monkeypatch):
    _set_required(monkeypatch)
    config = load_config()
    assert isinstance(config, Config)
    assert config.slack_app_token == "xapp-1-test"
    assert config.database_url == "postgresql+asyncpg://u:p@localhost/db"


def test_defaults_applied_when_optional_values_missing(monkeypatch):
    _set_required(monkeypatch)
    config = load_config()
    assert config.context_window == 20
    assert config.agent_timeout_seconds == 60.0
    assert config.max_message_length == 4000


@pytest.mark.parametrize(
    "name", ["SLACK_APP_TOKEN", "SLACK_BOT_TOKEN", "DEEPSEEK_API_KEY", "DATABASE_URL"]
)
def test_missing_required_variable_raises(monkeypatch, name):
    _set_required(monkeypatch)
    monkeypatch.delenv(name)
    with pytest.raises(ConfigError, match=name):
        load_config()


def test_blank_required_variable_raises(monkeypatch):
    _set_required(monkeypatch)
    monkeypatch.setenv("SLACK_APP_TOKEN", "   ")
    with pytest.raises(ConfigError, match="SLACK_APP_TOKEN"):
        load_config()


def test_optional_values_are_honored(monkeypatch):
    _set_required(monkeypatch)
    monkeypatch.setenv("CONTEXT_WINDOW", "5")
    monkeypatch.setenv("AGENT_TIMEOUT_SECONDS", "12.5")
    monkeypatch.setenv("MAX_MESSAGE_LENGTH", "1000")
    config = load_config()
    assert config.context_window == 5
    assert config.agent_timeout_seconds == 12.5
    assert config.max_message_length == 1000


def test_invalid_integer_raises(monkeypatch):
    _set_required(monkeypatch)
    monkeypatch.setenv("CONTEXT_WINDOW", "abc")
    with pytest.raises(ConfigError, match="CONTEXT_WINDOW"):
        load_config()


def test_invalid_float_raises(monkeypatch):
    _set_required(monkeypatch)
    monkeypatch.setenv("AGENT_TIMEOUT_SECONDS", "soon")
    with pytest.raises(ConfigError, match="AGENT_TIMEOUT_SECONDS"):
        load_config()


def test_nonpositive_values_rejected(monkeypatch):
    _set_required(monkeypatch)
    monkeypatch.setenv("CONTEXT_WINDOW", "0")
    with pytest.raises(ConfigError, match="CONTEXT_WINDOW"):
        load_config()
    monkeypatch.setenv("CONTEXT_WINDOW", "5")
    monkeypatch.setenv("AGENT_TIMEOUT_SECONDS", "0")
    with pytest.raises(ConfigError, match="AGENT_TIMEOUT_SECONDS"):
        load_config()
