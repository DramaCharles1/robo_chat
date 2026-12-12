"""Environment-driven configuration, validated at startup (FR-011).

All connection details and credentials come from environment variables,
never from hard-coded values.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


class ConfigError(ValueError):
    """Raised when required configuration is missing or invalid."""


@dataclass(frozen=True, slots=True)
class Config:
    """Validated runtime configuration.

    Attributes:
        slack_app_token: Slack app-level token for Socket Mode (``xapp-...``).
        slack_bot_token: Slack bot token for reading/replying in DMs (``xoxb-...``).
        deepseek_api_key: DeepSeek API key used as Bearer credentials.
        database_url: SQLAlchemy async connection string for PostgreSQL.
        context_window: Number of most recent messages sent with each agent request.
        agent_timeout_seconds: Timeout for each agent request.
        max_message_length: Maximum accepted message length in characters.
    """

    slack_app_token: str
    slack_bot_token: str
    deepseek_api_key: str
    database_url: str
    context_window: int
    agent_timeout_seconds: float
    max_message_length: int


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"Missing required environment variable: {name}")
    return value


def _int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"Environment variable {name} must be an integer, got {raw!r}") from exc
    if value < minimum:
        raise ConfigError(f"Environment variable {name} must be >= {minimum}, got {value}")
    return value


def _float(name: str, default: float, minimum: float = 0.0) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigError(f"Environment variable {name} must be a number, got {raw!r}") from exc
    if value <= minimum:
        raise ConfigError(f"Environment variable {name} must be > {minimum}, got {value}")
    return value


def load_config() -> Config:
    """Read and validate configuration from the environment.

    Raises:
        ConfigError: When a required variable is missing or a value is invalid.
    """
    return Config(
        slack_app_token=_required("SLACK_APP_TOKEN"),
        slack_bot_token=_required("SLACK_BOT_TOKEN"),
        deepseek_api_key=_required("DEEPSEEK_API_KEY"),
        database_url=_required("DATABASE_URL"),
        context_window=_int("CONTEXT_WINDOW", 20),
        agent_timeout_seconds=_float("AGENT_TIMEOUT_SECONDS", 60.0),
        max_message_length=_int("MAX_MESSAGE_LENGTH", 4000),
    )
