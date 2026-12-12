"""Structured JSON logging with correlation identifiers and redaction (FR-009, FR-010).

Design guarantees (constitution V):

- Every relay event carries ``correlation_id``, ``direction``, and ``outcome``.
- Message content is never passed to :func:`log_relay_event` (metadata only),
  so personal message content cannot reach the logs.
- Secrets and tokens in any string field are masked by redaction patterns.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any, Literal

Direction = Literal["to-agent", "to-chat"]
Outcome = Literal[
    "started",
    "success",
    "validation-rejected",
    "agent-error",
    "timeout",
    "db-unavailable",
    "chat-error",
]

REDACTION_PLACEHOLDER = "[REDACTED]"

# Order matters: specific token patterns before the generic Bearer pattern.
_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"xox[bpa]-[0-9A-Za-z-]{10,}"),
    re.compile(r"xapp-[0-9A-Za-z-]{10,}"),
    re.compile(r"sk-[0-9A-Za-z-]{10,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]+"),
    # Email addresses count as personal data (never logged).
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
)


def redact_text(value: str) -> str:
    """Return ``value`` with secrets, tokens, and personal data masked."""
    result = value
    for pattern in _SECRET_PATTERNS:
        result = pattern.sub(REDACTION_PLACEHOLDER, result)
    return result


def redact_record(record: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of ``record`` with secret patterns masked in every string value."""
    return {
        key: redact_text(value) if isinstance(value, str) else value
        for key, value in record.items()
    }


class JsonFormatter(logging.Formatter):
    """Emit each log record as a single line of JSON with redaction applied."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra = getattr(record, "json_fields", None)
        if isinstance(extra, dict):
            payload.update(extra)
        return json.dumps(redact_record(payload))


def get_logger(name: str = "robo_chat") -> logging.Logger:
    """Return a logger configured with the JSON formatter (idempotent)."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def log_relay_event(
    logger: logging.Logger,
    *,
    correlation_id: str,
    direction: Direction,
    outcome: Outcome,
    chat_id: str | None = None,
    error_type: str | None = None,
) -> None:
    """Emit one structured record for a relay leg (FR-009).

    Deliberately accepts metadata only; message text cannot be logged
    through this interface (FR-010). ``error_type`` records the exception
    class name (never the message, which may contain sensitive data).
    """
    fields: dict[str, Any] = {
        "correlation_id": correlation_id,
        "direction": direction,
        "outcome": outcome,
    }
    if chat_id is not None:
        fields["chat_id"] = chat_id
    if error_type is not None:
        fields["error_type"] = error_type
    logger.info("relay event", extra={"json_fields": fields})
