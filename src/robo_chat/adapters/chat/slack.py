"""Slack reference chat adapter (contracts/chat-adapter.md).

Connects via Socket Mode (WebSocket — no public HTTP endpoint) using an
app-level token, and reads/answers 1:1 direct messages (``message.im``) with
a bot token. All Slack-specific handling stays inside this adapter (FR-003).
"""

from __future__ import annotations

from slack_sdk.socket_mode.aiohttp import SocketModeClient
from slack_sdk.socket_mode.request import SocketModeRequest
from slack_sdk.socket_mode.response import SocketModeResponse
from slack_sdk.web.async_client import AsyncWebClient

from robo_chat.core.message import make_message
from robo_chat.ports.chat import InboundHandler


class SlackChatAdapter:
    """Receives DMs from Slack and posts replies back to the same channel.

    Args:
        app_token: Slack app-level token (``xapp-...``) with the
            ``connections:write`` scope; opens the Socket Mode connection.
        bot_token: Slack bot token (``xoxb-...``) with ``chat:write``,
            ``im:history``, and ``im:read`` scopes.
    """

    def __init__(self, *, app_token: str, bot_token: str) -> None:
        self._web_client = AsyncWebClient(token=bot_token)
        self._socket = SocketModeClient(app_token=app_token, web_client=self._web_client)
        self._handler: InboundHandler | None = None

    async def start(self, handler: InboundHandler) -> None:
        """Connect the socket and start delivering normalized inbound messages."""
        self._handler = handler
        self._socket.socket_mode_request_listeners.append(self._process)
        await self._socket.connect()

    async def stop(self) -> None:
        """Disconnect the socket."""
        self._handler = None
        await self._socket.close()

    async def send_reply(self, chat_id: str, text: str) -> None:
        """Post ``text`` back to the originating DM channel (FR-002)."""
        await self._web_client.chat_postMessage(channel=chat_id, text=text)

    async def _process(self, client: SocketModeClient, req: SocketModeRequest) -> None:
        """Handle one Socket Mode request: ack and forward new user DMs."""
        if req.type != "events_api":
            return
        await client.send_socket_mode_response(SocketModeResponse(envelope_id=req.envelope_id))
        event = req.payload.get("event") or {}
        if event.get("type") != "message" or event.get("subtype") is not None:
            return  # only new user messages (no bot_message, message_changed, ...)
        text = (event.get("text") or "").strip()
        channel = (event.get("channel") or "").strip()
        if not text or not channel:
            return
        if self._handler is None:
            return
        await self._handler(make_message(chat_id=channel, role="user", text=text))
