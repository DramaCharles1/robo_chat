"""Unit tests for the DeepSeek reference agent adapter (OpenAI-compatible API)."""

from __future__ import annotations

import httpx
import pytest

from robo_chat.adapters.agent.deepseek import DeepSeekAgentAdapter
from robo_chat.core.message import Message
from robo_chat.ports.agent import AgentError, AgentTimeoutError


class FakeResponse:
    def __init__(self, status_code: int = 200, json_data: dict | None = None) -> None:
        self.status_code = status_code
        self._json = json_data or {"choices": [{"message": {"content": "deep reply"}}]}

    def json(self) -> dict:
        return self._json


class FakeHttpClient:
    def __init__(self, response: FakeResponse | None = None, exc: Exception | None = None) -> None:
        self.response = response or FakeResponse()
        self.exc = exc
        self.calls: list[tuple[str, dict, dict]] = []

    async def post(self, url: str, json: dict | None = None, headers: dict | None = None):
        self.calls.append((url, json or {}, headers or {}))
        if self.exc is not None:
            raise self.exc
        return self.response


def _messages() -> list[Message]:
    return [
        Message(correlation_id="c1", chat_id="chat-1", role="user", text="who are you?"),
    ]


def _adapter(client: FakeHttpClient) -> DeepSeekAgentAdapter:
    return DeepSeekAgentAdapter(api_key="sk-secret-key-123456", http_client=client)


async def test_request_uses_openai_compatible_body():
    client = FakeHttpClient()
    adapter = _adapter(client)

    reply = await adapter.request(_messages(), timeout_seconds=30.0)

    url, payload, headers = client.calls[0]
    assert url == "https://api.deepseek.com/chat/completions"
    assert headers == {"Authorization": "Bearer sk-secret-key-123456"}
    assert payload["model"] == "deepseek-flash"
    assert payload["stream"] is False
    assert payload["messages"] == [{"role": "user", "content": "who are you?"}]
    assert reply == "deep reply"


async def test_http_error_maps_to_agent_error():
    client = FakeHttpClient(response=FakeResponse(status_code=500))
    adapter = _adapter(client)

    with pytest.raises(AgentError):
        await adapter.request(_messages(), timeout_seconds=30.0)


async def test_timeout_maps_to_agent_timeout_error():
    client = FakeHttpClient(exc=httpx.TimeoutException("timed out"))
    adapter = _adapter(client)

    with pytest.raises(AgentTimeoutError):
        await adapter.request(_messages(), timeout_seconds=30.0)


async def test_network_error_maps_to_agent_error():
    client = FakeHttpClient(exc=httpx.ConnectError("refused"))
    adapter = _adapter(client)

    with pytest.raises(AgentError):
        await adapter.request(_messages(), timeout_seconds=30.0)


async def test_empty_content_raises_agent_error():
    client = FakeHttpClient(
        response=FakeResponse(json_data={"choices": [{"message": {"content": "  "}}]})
    )
    adapter = _adapter(client)

    with pytest.raises(AgentError):
        await adapter.request(_messages(), timeout_seconds=30.0)
