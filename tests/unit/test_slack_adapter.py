"""Unit tests for the Slack reference chat adapter (Socket Mode mapping)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from robo_chat.adapters.chat import slack
from robo_chat.core.message import Message


class FakeWebClient:
    def __init__(self, **kwargs) -> None:
        self.token = kwargs.get("token")
        self.posted: list[tuple[str, str]] = []

    async def chat_postMessage(self, channel: str, text: str) -> None:
        self.posted.append((channel, text))


class FakeSocketClient:
    def __init__(self, **kwargs) -> None:
        self.app_token = kwargs.get("app_token")
        self.web_client = kwargs.get("web_client")
        self.socket_mode_request_listeners: list = []
        self.connected = False
        self.closed = False
        self.acks: list[str] = []

    async def connect(self) -> None:
        self.connected = True

    async def close(self) -> None:
        self.closed = True

    async def send_socket_mode_response(self, response) -> None:
        self.acks.append(response.envelope_id)


@pytest.fixture
def adapter(monkeypatch):
    monkeypatch.setattr(slack, "AsyncWebClient", FakeWebClient)
    monkeypatch.setattr(slack, "SocketModeClient", FakeSocketClient)
    return slack.SlackChatAdapter(app_token="xapp-test", bot_token="xoxb-test")


def _request(
    req_type: str = "events_api",
    event_type: str = "message",
    subtype: str | None = None,
    text: str = "hello",
    channel: str = "C123",
) -> SimpleNamespace:
    return SimpleNamespace(
        type=req_type,
        envelope_id="env-1",
        payload={
            "event": {"type": event_type, "subtype": subtype, "text": text, "channel": channel}
        },
    )


async def test_start_connects_and_registers_handler(adapter):
    recorded: list[Message] = []

    async def handler(message: Message) -> None:
        recorded.append(message)

    await adapter.start(handler)

    assert adapter._socket.connected
    assert len(adapter._socket.socket_mode_request_listeners) == 1


async def test_message_event_is_normalized_and_forwarded(adapter):
    recorded: list[Message] = []

    async def handler(message: Message) -> None:
        recorded.append(message)

    await adapter.start(handler)
    await adapter._process(adapter._socket, _request(text="hi there", channel="C42"))

    assert len(recorded) == 1
    assert recorded[0].chat_id == "C42"
    assert recorded[0].role == "user"
    assert recorded[0].text == "hi there"
    assert adapter._socket.acks == ["env-1"]


async def test_bot_messages_are_ignored(adapter):
    recorded: list[Message] = []

    async def handler(message: Message) -> None:
        recorded.append(message)

    await adapter.start(handler)
    await adapter._process(adapter._socket, _request(subtype="bot_message"))

    assert recorded == []


async def test_non_message_events_are_ignored(adapter):
    recorded: list[Message] = []

    async def handler(message: Message) -> None:
        recorded.append(message)

    await adapter.start(handler)
    await adapter._process(adapter._socket, _request(event_type="app_mention"))

    assert recorded == []


async def test_empty_message_ignored(adapter):
    recorded: list[Message] = []

    async def handler(message: Message) -> None:
        recorded.append(message)

    await adapter.start(handler)
    await adapter._process(adapter._socket, _request(text="   "))

    assert recorded == []


async def test_non_events_api_requests_are_ignored(adapter):
    await adapter.start(lambda message: None)
    await adapter._process(adapter._socket, _request(req_type="interactive"))
    assert adapter._socket.acks == []


async def test_send_reply_posts_to_channel(adapter):
    await adapter.send_reply("C42", "answer")
    assert adapter._web_client.posted == [("C42", "answer")]


async def test_process_without_start_is_safe(adapter):
    """Messages arriving before start() are ignored (handler not yet set)."""
    await adapter._process(adapter._socket, _request(text="hi", channel="C1"))
    assert adapter._socket.acks == ["env-1"]


async def test_stop_disconnects(adapter):
    await adapter.start(lambda message: None)
    await adapter.stop()
    assert adapter._socket.closed
