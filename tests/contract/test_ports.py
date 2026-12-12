"""Contract tests for the boundary interfaces (FR-003, FR-004, FR-005)."""

from __future__ import annotations

from robo_chat.core.message import Message
from robo_chat.ports.agent import AgentAdapter, AgentError, AgentTimeoutError
from robo_chat.ports.chat import ChatAdapter
from robo_chat.ports.context import ContextStore, ContextStoreError, ContextUnavailableError


class FakeChatAdapter:
    """General-purpose chat fake used across the test suite."""

    def __init__(self) -> None:
        self.handler = None
        self.replies: list[tuple[str, str]] = []

    async def start(self, handler) -> None:
        self.handler = handler

    async def stop(self) -> None:
        self.handler = None

    async def send_reply(self, chat_id: str, text: str) -> None:
        self.replies.append((chat_id, text))


class FakeAgentAdapter:
    """General-purpose agent fake used across the test suite."""

    def __init__(self, reply: str = "fake reply") -> None:
        self.reply = reply
        self.requests: list[list[Message]] = []

    async def request(self, messages: list[Message], timeout_seconds: float) -> str:
        self.requests.append(messages)
        return self.reply


class FakeContextStore:
    """General-purpose in-memory context store used across the test suite."""

    def __init__(self) -> None:
        self.messages: list[Message] = []

    async def get_context(self, chat_id: str, limit: int = 20) -> list[Message]:
        return [m for m in self.messages if m.chat_id == chat_id][-limit:]

    async def append(self, chat_id: str, messages: list[Message]) -> None:
        self.messages.extend(messages)


def test_fake_chat_adapter_conforms_to_protocol():
    assert isinstance(FakeChatAdapter(), ChatAdapter)


def test_fake_agent_adapter_conforms_to_protocol():
    assert isinstance(FakeAgentAdapter(), AgentAdapter)


def test_fake_context_store_conforms_to_protocol():
    assert isinstance(FakeContextStore(), ContextStore)


def test_missing_method_does_not_conform_to_chat_adapter():
    class Broken:
        async def start(self, handler) -> None: ...
        async def stop(self) -> None: ...

    assert not isinstance(Broken(), ChatAdapter)


def test_agent_error_hierarchy():
    assert issubclass(AgentTimeoutError, AgentError)


def test_context_error_hierarchy():
    assert issubclass(ContextUnavailableError, ContextStoreError)


def test_canonical_message_shape_accepted_by_fakes():
    msg = Message(correlation_id="corr-1", chat_id="chat-1", role="user", text="hi")
    store = FakeContextStore()
    store.messages.append(msg)
    assert store.messages[0].role == "user"
    assert store.messages[0].text == "hi"
