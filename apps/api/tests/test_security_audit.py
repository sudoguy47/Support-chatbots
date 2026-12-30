"""Regression tests for the release-audit security fixes (audit F-01…F-10)."""

import json

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.services.knowledge import _guard_url
from tests.conftest import make_kb_agent, register_org

GUIDE = "# Guide\nSupport hours are Monday to Friday, 9:00 to 18:00. Refunds are checked before approval.\n"


def test_production_requires_strong_jwt_secret():
    with pytest.raises(ValidationError):
        Settings(environment="production", jwt_secret="short", _env_file=None)
    with pytest.raises(ValidationError):
        Settings(environment="production", jwt_secret="dev-only-change-me", _env_file=None)
    with pytest.raises(ValidationError):
        Settings(environment="production", jwt_secret="x" * 40, secrets_encryption_key="", _env_file=None)
    # Strong secret + encryption key passes.
    Settings(environment="production", jwt_secret="x" * 40,
             secrets_encryption_key="y" * 44, _env_file=None)


def test_ssrf_guard_rejects_metadata_and_loopback():
    for bad in ("http://169.254.169.254/latest/meta-data/", "http://localhost/admin", "http://127.0.0.1/x"):
        with pytest.raises(ValueError):
            _guard_url(bad)
    with pytest.raises(ValueError):
        _guard_url("ftp://example.com/file")


def test_whatsapp_fail_closed_without_app_secret(client):
    _, headers = register_org(client, "WaNoSecret")
    acct = client.post("/channels", json={
        "kind": "WHATSAPP", "external_account_id": "PN999", "display_name": "No-secret line",
        "credentials": {"phone_number_id": "PN999"}, "config": {},
    }, headers=headers)
    assert acct.status_code == 201, acct.text
    payload = {"entry": [{"changes": [{"value": {"messages": [
        {"id": "wamid.x", "from": "8801", "type": "text", "text": {"body": "hi"}}]}}]}]}
    resp = client.post("/webhooks/whatsapp?phone_number_id=PN999",
                       content=json.dumps(payload).encode(),
                       headers={"content-type": "application/json",
                                "x-hub-signature-256": "sha256=whatever"})
    assert resp.status_code == 503  # fail closed: cannot verify -> reject


def test_tool_allowlist_blocks_refund_tool(client):
    _, headers = register_org(client, "AllowCo")
    kb_id, agent_id = make_kb_agent(client, headers, guide_text=GUIDE)
    # New version enabling ONLY search_knowledge: refund tool not enabled.
    v = client.post(f"/agents/{agent_id}/versions", json={
        "system_instructions": "helpful", "knowledge_base_ids": [kb_id],
        "tool_ids": ["search_knowledge"], "supported_languages": ["en", "bn"],
    }, headers=headers)
    assert v.status_code == 201, v.text
    client.post(f"/agents/{agent_id}/publish", headers=headers)
    conv = client.post("/conversations", json={"agent_id": agent_id,
                                               "customer": {"display_name": "Pat"}}, headers=headers)
    conv_id = conv.json()["id"]
    resp = client.post(f"/conversations/{conv_id}/messages",
                       json={"text": "I want a refund for my order, refund my $50 please",
                             "assurance": "VERIFIED"}, headers=headers)
    body = resp.json()
    assert body["outcome"] == "REFUSED_AND_ESCALATED"
    denied = [t for t in body["tool_executions"] if t["status"] == "DENIED"]
    assert denied and denied[0]["tool"] == "request_refund"
    cases = client.get("/refund-cases", headers=headers).json()
    assert cases == []  # no case created by a non-enabled tool


def test_mcp_http_requires_bearer_token():
    from app.mcp_server import build_app

    with TestClient(build_app(), raise_server_exceptions=False) as c:
        resp = c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                      headers={"Accept": "application/json, text/event-stream",
                               "Content-Type": "application/json"})
        assert resp.status_code == 401


def test_login_rate_limit(client, monkeypatch):
    monkeypatch.delenv("RATE_LIMIT_DISABLED", raising=False)
    codes = []
    for _ in range(40):
        r = client.post("/auth/login", json={"email": "nobody@example.com", "password": "wrong-password"})
        codes.append(r.status_code)
        if r.status_code == 429:
            break
    assert 429 in codes


def test_upload_rejects_executables(client):
    _, headers = register_org(client, "UploadCo")
    kb = client.post("/knowledge/bases", json={"name": "KB"}, headers=headers).json()
    resp = client.post(f"/knowledge/bases/{kb['id']}/documents/upload", headers=headers,
                       files={"file": ("evil.exe", b"MZ" + b"\x00" * 100, "application/octet-stream")})
    assert resp.status_code == 422
    resp2 = client.post(f"/knowledge/bases/{kb['id']}/documents/upload", headers=headers,
                        files={"file": ("notes.txt", b"hello world", "text/plain")})
    assert resp2.status_code == 201
