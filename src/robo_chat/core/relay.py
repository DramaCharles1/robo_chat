"""Core relay orchestration: chat → agent → chat (FR-001/FR-002).

The relay depends only on the boundary interfaces in :mod:`robo_chat.ports`;
it never imports chat- or agent-specific SDKs (FR-003/FR-004, contract T013).
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from robo_chat.core.message import MAX_MESSAGE_LENGTH, Message
from robo_chat.core.observability import get_logger, log_relay_event
from robo_chat.ports.agent import AgentAdapter, AgentError, AgentTimeoutError
from robo_chat.ports.chat import ChatAdapter
from robo_chat.ports.context import ContextStore, ContextUnavailableError

GENERIC_FAILURE_MESSAGE = (
    "Sorry, something went wrong while processing your message. Please try again."
)
TIMEOUT_MESSAGE = "The agent took too long to respond. Please try again."
DB_FAILURE_MESSAGE = "I could not load the conversation right now. Please try again."


@dataclass(frozen=True, slots=True)
class RelayConfig:
    """Tunable relay behavior.

    Attributes:
        context_window: Number of most recent stored messages sent with each
            agent request (FR-018).
        agent_timeout_seconds: Per-request agent timeout (FR-008).
        db_retry_attempts: Retry count for the context store (FR-019).
        db_retry_delay_seconds: Delay between context store retries (FR-019).
    """

    context_window: int = 20
    agent_timeout_seconds: float = 60.0
    db_retry_attempts: int = 3
    db_retry_delay_seconds: float = 0.5

    def __post_init__(self) -> None:
        if self.context_window < 1:
            raise ValueError(f"context_window must be >= 1, got {self.context_window}")
        if self.agent_timeout_seconds <= 0:
            raise ValueError(f"agent_timeout_seconds must be > 0, got {self.agent_timeout_seconds}")
        if self.db_retry_attempts < 1:
            raise ValueError(f"db_retry_attempts must be >= 1, got {self.db_retry_attempts}")
        if self.db_retry_delay_seconds < 0:
            raise ValueError(
                f"db_retry_delay_seconds must be >= 0, got {self.db_retry_delay_seconds}"
            )


class Relay:
    """Orchestrates each inbound user message through the full relay loop.

    Args:
        chat: The connected chat application (ChatAdapter port).
        agent: The connected agent (AgentAdapter port).
        store: The conversation context persistence (ContextStore port).
        config: Tunable behavior; defaults to :class:`RelayConfig`.
        logger: Logger for structured relay events; defaults to the package
            logger.

    Raises:
        TypeError: When a dependency does not implement its port interface.
    """

    def __init__(
        self,
        *,
        chat: ChatAdapter,
        agent: AgentAdapter,
        store: ContextStore,
        config: RelayConfig | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        if not isinstance(chat, ChatAdapter):
            raise TypeError("chat must implement the ChatAdapter port")
        if not isinstance(agent, AgentAdapter):
            raise TypeError("agent must implement the AgentAdapter port")
        if not isinstance(store, ContextStore):
            raise TypeError("store must implement the ContextStore port")
        self._chat = chat
        self._agent = agent
        self._store = store
        self._config = config or RelayConfig()
        self._logger = logger or get_logger("robo_chat.relay")

    async def handle_message(self, message: Message) -> None:
        """Process one inbound user message through the full relay loop.

        Every round trip logs one ``to-agent`` record (outcome ``started``)
        and one terminal ``to-chat`` record (FR-009).
        """
        correlation_id = message.correlation_id
        chat_id = message.chat_id
        log_relay_event(
            self._logger,
            correlation_id=correlation_id,
            direction="to-agent",
            outcome="started",
            chat_id=chat_id,
        )

        try:
            context = await self._load_context(chat_id)
        except ContextUnavailableError:
            await self._send_and_log(chat_id, DB_FAILURE_MESSAGE, correlation_id, "db-unavailable")
            return

        agent_messages = [*context, message]
        try:
            reply_text = await asyncio.wait_for(
                self._agent.request(agent_messages, self._config.agent_timeout_seconds),
                timeout=self._config.agent_timeout_seconds,
            )
        except (TimeoutError, AgentTimeoutError):
            await self._send_and_log(chat_id, TIMEOUT_MESSAGE, correlation_id, "timeout")
            return
        except AgentError:
            await self._send_and_log(
                chat_id, GENERIC_FAILURE_MESSAGE, correlation_id, "agent-error"
            )
            return

        try:
            reply_message = self._make_reply(correlation_id, chat_id, reply_text)
        except AgentError:
            await self._send_and_log(
                chat_id, GENERIC_FAILURE_MESSAGE, correlation_id, "agent-error"
            )
            return

        await self._send(chat_id, reply_message.text, correlation_id)
        try:
            await self._store.append(chat_id, [message, reply_message])
        except ContextUnavailableError:
            log_relay_event(
                self._logger,
                correlation_id=correlation_id,
                direction="to-chat",
                outcome="db-unavailable",
                chat_id=chat_id,
            )
            return
        log_relay_event(
            self._logger,
            correlation_id=correlation_id,
            direction="to-chat",
            outcome="success",
            chat_id=chat_id,
        )

    async def _load_context(self, chat_id: str) -> list[Message]:
        """Load the context window, retrying briefly on outages (FR-019)."""
        last_error: ContextUnavailableError | None = None
        for attempt in range(1, self._config.db_retry_attempts + 1):
            try:
                return await self._store.get_context(chat_id, self._config.context_window)
            except ContextUnavailableError as exc:
                last_error = exc
                if attempt < self._config.db_retry_attempts:
                    await asyncio.sleep(self._config.db_retry_delay_seconds)
        raise ContextUnavailableError(str(last_error)) from last_error

    async def _send_and_log(
        self, chat_id: str, text: str, correlation_id: str, outcome: str
    ) -> None:
        await self._send(chat_id, text, correlation_id)
        log_relay_event(
            self._logger,
            correlation_id=correlation_id,
            direction="to-chat",
            outcome=outcome,
            chat_id=chat_id,
        )

    async def _send(self, chat_id: str, text: str, correlation_id: str) -> None:
        """Deliver a reply; chat-side failures are surfaced, never swallowed (FR-007)."""
        try:
            await self._chat.send_reply(chat_id, text)
        except Exception as exc:
            log_relay_event(
                self._logger,
                correlation_id=correlation_id,
                direction="to-chat",
                outcome="chat-error",
                chat_id=chat_id,
                error_type=type(exc).__name__,
            )
            raise

    @staticmethod
    def _make_reply(correlation_id: str, chat_id: str, reply_text: str) -> Message:
        """Validate the agent reply and build the canonical reply message.

        Empty replies raise :class:`AgentError`; oversized replies are
        truncated to ``MAX_MESSAGE_LENGTH`` (graceful, never crashes).
        """
        if not isinstance(reply_text, str) or not reply_text.strip():
            raise AgentError("agent returned an empty reply")
        text = reply_text[:MAX_MESSAGE_LENGTH]
        return Message(correlation_id=correlation_id, chat_id=chat_id, role="agent", text=text)
