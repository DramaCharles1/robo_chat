"""Unit tests for the canonical Message model (contracts/message-format.md)."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime

import pytest

from robo_chat.core.message import MAX_MESSAGE_LENGTH, Message, MessageValidationError


def _message(**overrides):
    values = {
        "correlation_id": "corr-1",
        "chat_id": "chat-42",
        "role": "user",
        "text": "hello",
        "timestamp": datetime(2026, 1, 1, tzinfo=UTC),
    }
    values.update(overrides)
    return Message(**values)


def test_valid_message_constructs():
    msg = _message()
    assert msg.chat_id == "chat-42"
    assert msg.role == "user"
    assert msg.text == "hello"
    assert msg.correlation_id == "corr-1"


def test_default_timestamp_is_set_when_omitted():
    before = datetime.now(UTC)
    msg = Message(correlation_id="c", chat_id="c1", role="agent", text="hi")
    assert before <= msg.timestamp <= datetime.now(UTC)


@pytest.mark.parametrize("text", ["", "   ", "\n\t"])
def test_empty_or_whitespace_text_rejected(text):
    with pytest.raises(MessageValidationError):
        _message(text=text)


@pytest.mark.parametrize("role", ["system", "USER", "assistant", ""])
def test_invalid_role_rejected(role):
    with pytest.raises(MessageValidationError):
        _message(role=role)


@pytest.mark.parametrize("field", ["correlation_id", "chat_id"])
@pytest.mark.parametrize("value", ["", "   "])
def test_empty_identifier_rejected(field, value):
    with pytest.raises(MessageValidationError):
        _message(**{field: value})


def test_text_at_max_length_accepted():
    _message(text="a" * MAX_MESSAGE_LENGTH)


def test_text_over_max_length_rejected():
    with pytest.raises(MessageValidationError):
        _message(text="a" * (MAX_MESSAGE_LENGTH + 1))


def test_messages_are_immutable():
    msg = _message()
    with pytest.raises(FrozenInstanceError):
        msg.text = "mutated"
