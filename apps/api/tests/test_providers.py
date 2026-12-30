"""Botpress/Voiceflow adapters + MCP tools, exercised with mocked transports
(no live provider calls, no fabricated success)."""

import asyncio
import json

import httpx
import pytest

from app.services.providers import BotpressChatClient, VoiceflowClient


def _botpress_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/v1/chat/users" and request.method == "POST":
        return httpx.Response(200, json={"user": {"id": "u1", "key": "user-key-1"}})
    if path == "/v1/chat/conversations" and request.method == "POST":
        return httpx.Response(201, json={"conversation": {"id": "conv-1"}})
    if path.endswith("/messages") and request.method == "POST":
        return httpx.Response(201, json={"message": {"id": "m1"}})
    if path.endswith("/messages") and request.method == "GET":
        return httpx.Response(200, json={"messages": [
            {"id": "m0", "userId": "user-key-1", "payload": {"type": "text", "text": "hi bot"}},
            {"id": "m2", "userId": "bot-1", "payload": {"type": "text", "text": "Hello from Botpress"}},
        ]})
    return httpx.Response(404, json={"error": path})


@pytest.mark.asyncio
async def test_botpress_chat_api_proxy_mapping():
    client = BotpressChatClient(api_token="pat-test", bot_id="bot-1",
                                transport=httpx.MockTransport(_botpress_handler))
    result = await client.run_turn(provider_user_id="wa-123", external_conversation_id=None,
                                   text="hi bot")
    assert result["external_conversation_id"] == "conv-1"
    assert result["user_key"] == "user-key-1"
    assert result["reply_text"] == "Hello from Botpress"


def _voiceflow_handler(request: httpx.Request) -> httpx.Response:
    if "/state/user/" in request.url.path:
        assert request.headers.get("authorization") == "vf-key"
        return httpx.Response(200, json=[{"type": "text", "payload": {"message": "VF reply"}}])
    if request.url.path.endswith("/v1/stable/knowledge-base/query"):
        body = json.loads(request.content)
        assert body["synthesis"] is False  # we ask for chunks, not provider synthesis by default
        return httpx.Response(200, json={"chunks": [{"text": "chunk"}]})
    return httpx.Response(404, json={})


@pytest.mark.asyncio
async def test_voiceflow_interact_and_kb_query():
    client = VoiceflowClient(api_key="vf-key", transport=httpx.MockTransport(_voiceflow_handler))
    out = await client.interact(user_id="u9", text="hello")
    assert out[0]["type"] == "text"
    kb = await client.query_knowledge_base(project_id="p1", environment="production",
                                           question="hours?", synthesis=False)
    assert kb["chunks"][0]["text"] == "chunk"


@pytest.mark.asyncio
async def test_mcp_tools_org_scoped(client):
    # Register an org through the API, then exercise MCP tool functions directly
    # with the org claim set the way the JWT middleware sets it.
    from tests.conftest import register_org

    data, headers = register_org(client, "McpCo")
    org_id = data["organization_id"]
    customer = client.post("/conversations", json={"agent_id": None,
                                                   "customer": {"display_name": "MCP Pat"}},
                           headers=headers)
    assert customer.status_code == 201

    from app import mcp_server

    mcp_server._org_var.set(org_id)
    # get_order_status never fabricates
    status = await mcp_server.get_order_status("ORD-1")
    assert status["available"] is False
    # create_support_ticket needs a customer id: grab it via conversations list
    convs = client.get("/conversations", headers=headers).json()
    customer_id = convs[0]["customer_id"]
    created = await mcp_server.create_support_ticket(customer_id=customer_id,
                                                     subject="Via MCP", description="test")
    assert created["created"] is True and created["ticket_id"]
    got = await mcp_server.get_ticket(created["ticket_id"])
    assert got["found"] is True and got["subject"] == "Via MCP"
    # Cross-org isolation: unknown ticket id is simply not found
    missing = await mcp_server.get_ticket("nonexistent-id")
    assert missing["found"] is False
    esc = await mcp_server.escalate_conversation(convs[0]["id"], reason="test escalation")
    assert esc["escalated"] is True
