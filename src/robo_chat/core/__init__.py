"""Core relay internals shared by the message model and the relay."""

from robo_chat.core.message import MAX_MESSAGE_LENGTH, Message, MessageValidationError, Role

__all__ = ["MAX_MESSAGE_LENGTH", "Message", "MessageValidationError", "Role"]
