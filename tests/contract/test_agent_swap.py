"""Contract test for agent adapter swappability (SC-003, FR-004, FR-021).

Two structurally different fake agent adapters (X and Y) both complete a
relay round trip against the same core relay, chat fake, and context store —
with all agent-specific differences confined to the adapter implementations.
"""

from __future__ import annotations

from collections import deque

from tests.fakes import FakeAgentAdapter, FakeChatAdapter, FakeContextStore

from robo_chat.core.message import Message
from robo_chat.core.relay import Relay, RelayConfig


class AgentAdapterY:
    """A second, structurally different agent fake (deque-based bookkeeping).

    Deliberately shares no implementation details with FakeAgentAdapter:
    different internal state and request recording. Both conform to the same
    AgentAdapter port.
    """

    def __init__(self, reply: str = "reply-from-y") -> None:
        self.reply = reply
        self.requests: deque[tuple[list[Message], float]] = deque()

    async def request(self, messages: list[Message], timeout_seconds: float) -> str:
        self.requests.append((list(messages), timeout_seconds))
        return self.reply


def _message(chat_id: str, text: str, correlation_id: str) -> Message:
    return Message(correlation_id=correlation_id, chat_id=chat_id, role="user", text=text)


def _round_trip(agent) -> tuple[FakeChatAdapter, FakeContextStore]:
    chat = FakeChatAdapter()
    store = FakeContextStore(messages=[_message("swap-agent-chat", "history", "corr-h")])
    relay = Relay(chat=chat, agent=agent, store=store, config=RelayConfig(context_window=5))
    return chat, store, relay


async def test_agent_adapter_x_completes_round_trip():
    agent = FakeAgentAdapter(reply="from-x")
    chat, store, relay = _round_trip(agent)
    await chat.start(relay.handle_message)
    await chat.emit(_message("swap-agent-chat", "ping", "corr-ping"))

    assert chat.replies == [("swap-agent-chat", "from-x")]
    assert [m.text for m in agent.requests[0][0]] == ["history", "ping"]
    assert [m.text for m in store.messages] == ["history", "ping", "from-x"]


async def test_agent_adapter_y_completes_same_round_trip():
    agent = AgentAdapterY()
    chat, store, relay = _round_trip(agent)
    await chat.start(relay.handle_message)
    await chat.emit(_message("swap-agent-chat", "ping", "corr-ping"))

    assert chat.replies == [("swap-agent-chat", "reply-from-y")]
    assert [m.text for m in agent.requests[0][0]] == ["history", "ping"]
    assert [m.text for m in store.messages] == ["history", "ping", "reply-from-y"]


async def test_swap_requires_no_core_chat_or_store_changes():
    """The same relay, chat fake, and store serve both agents unchanged (SC-003)."""
    agent_x = FakeAgentAdapter(reply="from-x")
    agent_y = AgentAdapterY()
    chat = FakeChatAdapter()
    store = FakeContextStore(messages=[_message("swap-agent-chat", "history", "corr-h")])

    relay_x = Relay(chat=chat, agent=agent_x, store=store, config=RelayConfig(context_window=5))
    await chat.start(relay_x.handle_message)
    await chat.emit(_message("swap-agent-chat", "ping-x", "corr-x"))

    relay_y = Relay(chat=chat, agent=agent_y, store=store, config=RelayConfig(context_window=5))
    await chat.start(relay_y.handle_message)
    await chat.emit(_message("swap-agent-chat", "ping-y", "corr-y"))

    assert chat.replies == [("swap-agent-chat", "from-x"), ("swap-agent-chat", "reply-from-y")]
    # Both agents received the canonical message shape through the same relay.
    assert [m.text for m in agent_x.requests[0][0]] == ["history", "ping-x"]
    assert [m.text for m in agent_y.requests[0][0]] == [
        "history",
        "ping-x",
        "from-x",
        "ping-y",
    ]
    assert [m.text for m in store.messages] == [
        "history",
        "ping-x",
        "from-x",
        "ping-y",
        "reply-from-y",
    ]
