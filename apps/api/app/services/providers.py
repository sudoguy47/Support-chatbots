"""Botpress & Voiceflow engine adapters (ADR-0003 spike-first; CHANNEL §5.4/§5.5).

These are transport adapters behind our AgentEnginePort. Our database stays
canonical; provider ids go in conversations.external_ref. Capabilities are
data-driven: unsupported operations raise UnsupportedOperation explicitly.
Live calls require customer-managed provider credentials (encrypted at rest);
unit tests exercise the mapping logic with mocked HTTP transports.
"""

from __future__ import annotations

import httpx


class UnsupportedOperation(Exception):
    pass


CAPABILITY_MATRIX = {
    "native": {
        "streaming_tokens": True, "media_in": True, "media_out": True,
        "interactive": True, "read_receipts": True, "kb": "own_qdrant",
        "human_takeover_mediated": True,
    },
    "botpress": {
        # Chat API (spike path): scoped to Botpress Chat integration.
        "streaming_tokens": False, "media_in": "partial", "media_out": "partial",
        "interactive": False, "read_receipts": False, "kb": "provider_or_own_via_chat",
        "human_takeover_mediated": "partial — provider-side sends cannot be per-message mediated in Chat-API mode",
    },
    "voiceflow": {
        "streaming_tokens": "verify_in_spike", "media_in": True, "media_out": "partial",
        "interactive": "partial", "read_receipts": False, "kb": "provider_kb_query_api_optional",
        "human_takeover_mediated": "partial — mediated by our proxy for API turns",
    },
    "whatsapp": {
        "streaming_tokens": False, "media_in": True, "media_out": True,
        "interactive": True, "read_receipts": True, "templates_required_outside_csw": True,
        "human_takeover_mediated": True,
    },
}


class BotpressChatClient:
    """Chat API proxy (POST /v1/chat/...). See docs/api-reference/chat-api."""

    def __init__(self, *, api_token: str, bot_id: str, base_url: str = "https://api.botpress.cloud",
                 transport: httpx.AsyncBaseTransport | None = None):
        self.api_token = api_token
        self.bot_id = bot_id
        self.base_url = base_url.rstrip("/")
        self.transport = transport

    def _headers(self, user_key: str = "") -> dict:
        h = {"Authorization": f"Bearer {self.api_token}", "Content-Type": "application/json",
             "x-bot-id": self.bot_id}
        if user_key:
            h["x-user-key"] = user_key
        return h

    async def _post(self, path: str, headers: dict, json_body: dict) -> dict:
        async with httpx.AsyncClient(timeout=30, transport=self.transport) as client:
            resp = await client.post(f"{self.base_url}{path}", headers=headers, json=json_body)
            resp.raise_for_status()
            return resp.json()

    async def _get(self, path: str, headers: dict) -> dict:
        async with httpx.AsyncClient(timeout=30, transport=self.transport) as client:
            resp = await client.get(f"{self.base_url}{path}", headers=headers)
            resp.raise_for_status()
            return resp.json()

    async def ensure_user(self, provider_user_id: str) -> str:
        data = await self._post("/v1/chat/users", self._headers(),
                                {"name": provider_user_id, "pictureUrl": ""})
        user = data.get("user") or {}
        return user.get("key") or data.get("key") or ""

    async def create_conversation(self, user_key: str) -> str:
        data = await self._post("/v1/chat/conversations", self._headers(user_key), {})
        conv = data.get("conversation") or {}
        return conv.get("id") or data.get("id") or ""

    async def send_message(self, user_key: str, conversation_id: str, text: str) -> dict:
        return await self._post(f"/v1/chat/conversations/{conversation_id}/messages",
                                self._headers(user_key), {"type": "text", "text": text})

    async def list_messages(self, user_key: str, conversation_id: str) -> list[dict]:
        data = await self._get(f"/v1/chat/conversations/{conversation_id}/messages",
                               self._headers(user_key))
        return data.get("messages") or []

    async def run_turn(self, *, provider_user_id: str, external_conversation_id: str | None,
                       text: str) -> dict:
        """One proxied turn: ensure user/conversation, send, poll for bot reply."""
        user_key = await self.ensure_user(provider_user_id)
        conv_id = external_conversation_id or await self.create_conversation(user_key)
        await self.send_message(user_key, conv_id, text)
        messages = await self.list_messages(user_key, conv_id)
        bot_texts = [m.get("payload", {}).get("text", "") for m in messages
                     if (m.get("userId") not in (None, user_key)) and m.get("payload", {}).get("text")]
        return {"external_conversation_id": conv_id, "user_key": user_key,
                "reply_text": "\n".join(bot_texts), "messages": messages}


class VoiceflowClient:
    """General Runtime API (interact) + Knowledge Base query (optional)."""

    def __init__(self, *, api_key: str, runtime_base: str = "https://general-runtime.voiceflow.com",
                 realtime_base: str = "https://realtime-api.voiceflow.com",
                 transport: httpx.AsyncBaseTransport | None = None):
        self.api_key = api_key
        self.runtime_base = runtime_base.rstrip("/")
        self.realtime_base = realtime_base.rstrip("/")
        self.transport = transport

    def _h(self) -> dict:
        return {"Authorization": self.api_key, "Content-Type": "application/json"}

    async def interact(self, *, user_id: str, text: str) -> dict:
        async with httpx.AsyncClient(timeout=30, transport=self.transport) as client:
            resp = await client.post(
                f"{self.runtime_base}/state/user/{user_id}/interact",
                headers={**self._h(), "versionID": "production"},
                json={"action": {"type": "text", "payload": text}})
            resp.raise_for_status()
            return resp.json()

    async def query_knowledge_base(self, *, project_id: str, environment: str, question: str,
                                   synthesis: bool = False) -> dict:
        async with httpx.AsyncClient(timeout=30, transport=self.transport) as client:
            resp = await client.post(
                f"{self.realtime_base}/v1/stable/knowledge-base/query",
                headers=self._h(),
                json={"question": question, "projectID": project_id,
                      "environmentAlias": environment, "version": "production",
                      "synthesis": synthesis, "chunkLimit": 5})
            resp.raise_for_status()
            return resp.json()
