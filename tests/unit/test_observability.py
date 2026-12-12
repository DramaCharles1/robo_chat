"""Unit tests for structured JSON logging and redaction (FR-009, FR-010)."""

from __future__ import annotations

import json
import logging
from io import StringIO

from robo_chat.core.observability import (
    JsonFormatter,
    get_logger,
    log_relay_event,
    redact_record,
    redact_text,
)


def test_redact_text_masks_slack_tokens():
    assert redact_text("token xoxb-12345678901234567890") == "token [REDACTED]"
    assert redact_text("xapp-1-A2B3C4D5E6F7") == "[REDACTED]"


def test_redact_text_masks_api_keys_and_bearer():
    assert redact_text("sk-abcdef1234567890") == "[REDACTED]"
    assert redact_text("Authorization: Bearer abcDEF123456") == "Authorization: [REDACTED]"


def test_redact_text_masks_email_addresses():
    assert redact_text("contact alice@example.com now") == "contact [REDACTED] now"


def test_redact_text_leaves_plain_text_untouched():
    assert redact_text("hello world") == "hello world"


def test_redact_record_masks_all_string_values():
    masked = redact_record(
        {"correlation_id": "c1", "token": "xoxb-11111111111111111111", "note": "ok"}
    )
    assert masked["token"] == "[REDACTED]"
    assert masked["correlation_id"] == "c1"
    assert masked["note"] == "ok"


def _capture(logger_name: str) -> tuple[logging.Logger, StringIO]:
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger(logger_name)
    logger.handlers = []
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger, stream


def test_formatter_emits_single_line_json():
    logger, stream = _capture("test.formatter")
    logger.info("hi", extra={"json_fields": {"a": 1}})
    record = json.loads(stream.getvalue())
    assert record["message"] == "hi"
    assert record["a"] == 1
    assert "level" in record


def test_formatter_redacts_secrets_in_fields():
    logger, stream = _capture("test.redact")
    logger.info("event", extra={"json_fields": {"token": "xoxb-22222222222222222222"}})
    record = json.loads(stream.getvalue())
    assert record["token"] == "[REDACTED]"


def test_relay_event_carries_correlation_direction_outcome():
    logger, stream = _capture("test.relay")
    log_relay_event(
        logger,
        correlation_id="corr-9",
        direction="to-agent",
        outcome="started",
        chat_id="chat-1",
    )
    record = json.loads(stream.getvalue())
    assert record["correlation_id"] == "corr-9"
    assert record["direction"] == "to-agent"
    assert record["outcome"] == "started"
    assert record["chat_id"] == "chat-1"
    assert "text" not in record


def test_relay_event_never_logs_message_content():
    logger, stream = _capture("test.no-content")
    log_relay_event(
        logger,
        correlation_id="corr-9",
        direction="to-chat",
        outcome="success",
        chat_id="chat-1",
    )
    raw = stream.getvalue()
    assert "alice@example.com" not in raw
    assert "xoxb" not in raw


def test_formatter_without_extra_fields_still_emits_json():
    logger, stream = _capture("test.no-extra")
    logger.info("plain message")
    record = json.loads(stream.getvalue())
    assert record["message"] == "plain message"


def test_formatter_handles_non_dict_extra_fields():
    logger, stream = _capture("test.non-dict-extra")
    logger.info("event", extra={"json_fields": "not-a-dict"})
    record = json.loads(stream.getvalue())
    assert record["message"] == "event"


def test_get_logger_configures_json_handler_once():
    first = get_logger("test.getlogger")
    second = get_logger("test.getlogger")
    assert first is second
    assert len(first.handlers) == 1
    assert isinstance(first.handlers[0].formatter, JsonFormatter)
