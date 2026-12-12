"""AgentAdapter boundary interface (contracts/agent-adapter.md).

All agent-specific invocation and response handling stays behind this
interface so any agent can be connected without changing the core relay
(FR-004).
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from robo_chat.core.message import Message


class AgentError(Exception):
    """Base error raised when the agent cannot produce a reply (FR-007)."""


class AgentTimeoutError(AgentError):
    """Raised when the agent exceeds the configured response timeout (FR-008)."""


@runtime_checkable
class AgentAdapter(Protocol):
    """An agent integration.

    Receives the canonical message list (stored context window first, the
    current user message last) and returns the agent's reply text.
    """

    async def request(self, messages: list[Message], timeout_seconds: float) -> str:
        """Invoke the agent and return its reply text.

        Raises:
            AgentTimeoutError: When the agent does not respond in time.
            AgentError: For any other failure producing a reply.
        """
        ...
