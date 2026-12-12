"""Contract test for chat adapter swappability (SC-002, FR-003, FR-021).

Two structurally different fake chat adapters (A and B) both complete a relay
round trip against the same core relay, agent fake, and context store — with
all chat-specific differences confined to the adapter implementations.
"""

from __future__ import annotations

from tests.fakes import FakeAgentAdapter, FakeChatAdapter, FakeContextStore

from robo_chat.core.message import Message
from robo_chat.core.relay import Relay, RelayConfig


class ChatAdapterB:
    """A second, structurally different chat fake (dict-based outbox).

    Deliberately shares no implementation details with FakeChatAdapter:
    different internal state, different reply bookkeeping. Both conform to
    the same ChatAdapter port.
    """

    def __init__(self) -> None:
        self._handler = None
        self.outbox: dict[str, list[str]] = {}

    async def start(self, handler) -> None:
        self._handler = handler

    async def stop(self) -> None:
        self._handler = None

    async def send_reply(self, chat_id: str, text: str) -> None:
        self.outbox.setdefault(chat_id, []).append(text)

    async def emit(self, message: Message) -> None:
        assert self._handler is not None
        await self._handler(message)


def _message(chat_id: str, text: str, correlation_id: str) -> Message:
    return Message(correlation_id=correlation_id, chat_id=chat_id, role="user", text=text)


async def test_chat_adapter_a_completes_round_trip():
    chat = FakeChatAdapter()
    agent = FakeAgentAdapter(reply="ok")
    store = FakeContextStore(messages=[_message("swap-chat", "history", "corr-h")])
    relay = Relay(chat=chat, agent=agent, store=store, config=RelayConfig(context_window=5))

    await chat.start(relay.handle_message)
    await chat.emit(_message("swap-chat", "ping", "corr-ping"))

    assert chat.replies == [("swap-chat", "ok")]
    assert [m.text for m in agent.requests[0][0]] == ["history", "ping"]
    assert [m.text for m in store.messages] == ["history", "ping", "ok"]


async def test_chat_adapter_b_completes_same_round_trip():
    chat = ChatAdapterB()
    agent = FakeAgentAdapter(reply="ok")
    store = FakeContextStore(messages=[_message("swap-chat", "history", "corr-h")])
    relay = Relay(chat=chat, agent=agent, store=store, config=RelayConfig(context_window=5))

    await chat.start(relay.handle_message)
    await chat.emit(_message("swap-chat", "ping", "corr-ping"))

    assert chat.outbox == {"swap-chat": ["ok"]}
    assert [m.text for m in agent.requests[0][0]] == ["history", "ping"]
    assert [m.text for m in store.messages] == ["history", "ping", "ok"]


async def test_swap_requires_no_core_agent_or_store_changes():
    """The same relay, agent fake, and store serve both adapters unchanged (SC-002)."""
    chat_a = FakeChatAdapter()
    chat_b = ChatAdapterB()
    agent = FakeAgentAdapter(reply="ok")
    store = FakeContextStore(messages=[_message("swap-chat", "history", "corr-h")])

    relay_a = Relay(chat=chat_a, agent=agent, store=store, config=RelayConfig(context_window=5))
    await chat_a.start(relay_a.handle_message)
    await chat_a.emit(_message("swap-chat", "ping-a", "corr-a"))

    relay_b = Relay(chat=chat_b, agent=agent, store=store, config=RelayConfig(context_window=5))
    await chat_b.start(relay_b.handle_message)
    await chat_b.emit(_message("swap-chat", "ping-b", "corr-b"))

    assert chat_a.replies == [("swap-chat", "ok")]
    assert chat_b.outbox == {"swap-chat": ["ok"]}
    # The agent saw canonical message shapes from both adapters; the second
    # request includes the first exchange because the store is shared.
    assert [m.role for m in agent.requests[0][0]] == ["user", "user"]
    assert [m.role for m in agent.requests[1][0]] == ["user", "user", "agent", "user"]
    assert [m.text for m in store.messages] == ["history", "ping-a", "ok", "ping-b", "ok"]
