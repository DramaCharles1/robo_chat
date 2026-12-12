"""DeepSeek reference agent adapter (contracts/agent-adapter.md).

Invokes the OpenAI-compatible DeepSeek chat completions API with a single
non-streaming request per relay round trip (v1 constraint). Tokens and
message content are never logged (FR-010).
"""

from __future__ import annotations

import httpx

from robo_chat.core.message import Message
from robo_chat.ports.agent import AgentError, AgentTimeoutError

BASE_URL = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-flash"


class DeepSeekAgentAdapter:
    """Invokes DeepSeek and returns the reply text.

    Args:
        api_key: DeepSeek API key used as Bearer credentials (supplied via
            environment, never hard-coded — FR-011).
        timeout_seconds: Default HTTP timeout; overridden per call by the
            relay's ``AGENT_TIMEOUT_SECONDS``.
        http_client: Optional httpx client (used by tests).
    """

    def __init__(
        self,
        *,
        api_key: str,
        timeout_seconds: float = 60.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._default_timeout = timeout_seconds
        self._client = http_client or httpx.AsyncClient(timeout=httpx.Timeout(timeout_seconds))

    async def request(self, messages: list[Message], timeout_seconds: float) -> str:
        """Invoke the agent with a single non-streaming chat completion.

        Args:
            messages: Stored context window first, current user message last.
            timeout_seconds: Per-request timeout (FR-008).

        Returns:
            The agent's reply text.

        Raises:
            AgentTimeoutError: When the request times out.
            AgentError: For HTTP errors, transport failures, or empty replies.
        """
        payload = {
            "model": MODEL,
            "messages": [{"role": m.role, "content": m.text} for m in messages],
            "stream": False,
        }
        headers = {"Authorization": f"Bearer {self._api_key}"}
        try:
            response = await self._client.post(BASE_URL, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise AgentTimeoutError(f"DeepSeek timed out: {exc}") from exc
        except httpx.HTTPError as exc:
            raise AgentError(f"DeepSeek request failed: {exc}") from exc
        if response.status_code >= 400:
            raise AgentError(f"DeepSeek API returned status {response.status_code}")
        content = ((response.json().get("choices") or [{}])[0].get("message") or {}).get(
            "content", ""
        )
        if not content or not content.strip():
            raise AgentError("agent returned an empty reply")
        return content
