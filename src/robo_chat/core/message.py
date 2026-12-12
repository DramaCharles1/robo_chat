"""Canonical internal message representation used across every boundary (FR-005).

See ``contracts/message-format.md`` for the full contract.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

Role = Literal["user", "agent"]

MAX_MESSAGE_LENGTH = 4000
"""Default maximum accepted message length in characters.

Mirrors the ``MAX_MESSAGE_LENGTH`` configuration option (default 4000).
"""


class MessageValidationError(ValueError):
    """Raised when a message fails boundary validation (FR-006)."""


@dataclass(frozen=True, slots=True)
class Message:
    """The single internal representation of a relayed message.

    Attributes:
        correlation_id: Unique identifier for the relay round trip (FR-009).
        chat_id: Identifier of the conversation the message belongs to (FR-014).
        role: ``user`` for messages from the chat, ``agent`` for agent replies.
        text: Message content; must be non-empty after trimming (FR-006).
        timestamp: UTC time the message was received; defaults to now.
    """

    correlation_id: str
    chat_id: str
    role: Role
    text: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        """Validate the message at construction (boundary validation, FR-006)."""
        if not isinstance(self.correlation_id, str) or not self.correlation_id.strip():
            raise MessageValidationError("correlation_id must be a non-empty string")
        if not isinstance(self.chat_id, str) or not self.chat_id.strip():
            raise MessageValidationError("chat_id must be a non-empty string")
        if self.role not in ("user", "agent"):
            raise MessageValidationError("role must be 'user' or 'agent'")
        if not isinstance(self.text, str) or not self.text.strip():
            raise MessageValidationError("text must be non-empty after trimming")
        if len(self.text) > MAX_MESSAGE_LENGTH:
            raise MessageValidationError(
                f"text must be at most {MAX_MESSAGE_LENGTH} characters, got {len(self.text)}"
            )


def make_message(
    *,
    chat_id: str,
    role: Role,
    text: str,
    correlation_id: str | None = None,
    timestamp: datetime | None = None,
) -> Message:
    """Build a canonical Message, generating a correlation id when omitted.

    Used by chat adapters to normalize platform messages into the canonical
    internal representation (FR-005).
    """
    return Message(
        correlation_id=correlation_id or uuid4().hex,
        chat_id=chat_id,
        role=role,
        text=text,
        timestamp=timestamp or datetime.now(UTC),
    )
