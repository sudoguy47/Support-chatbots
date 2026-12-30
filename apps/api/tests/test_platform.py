"""Core platform tests: auth/tenancy, RAG citations, trust flows (refund approval,
handover), WhatsApp signature security. The 100-question benchmark gets its own
module-level test in test_benchmark.py."""

from datetime import datetime, timezone

from app.domain import whatsapp as wa
from app.domain.policy import contains_unsupported_commitment
from tests.conftest import make_kb_agent, register_org

GUIDE = """# Support Guide
Acme support is available Monday to Friday, 9:00 to 18:00 (GMT+6).
The support email is support@acme.example.
Refund eligibility depends on the product and return window. A refund is not approved automatically when requested: the case is checked, then approved or declined, then processed. Support chat cannot guarantee a refund.
Customers can ask for a human agent at any time.
"""


def test_register_login_and_tenant_isolation(client):
    data_a, headers_a = register_org(client, "Alpha")
    data_b, headers_b = register_org(client, "Beta")
    kb_id, agent_id = make_kb_agent(client, headers_a, guide_text=GUIDE)

    # B cannot see A's knowledge base documents or agents.
    resp = client.get("/knowledge/bases", headers=headers_b)
    assert resp.status_code == 200 and resp.json() == []
    resp = client.get(f"/agents/{agent_id}", headers=headers_b)
    assert resp.status_code == 404
    resp = client.get("/conversations", headers=headers_b)
    assert resp.json() == []

    # Login works and refresh rotation rejects reuse of the old token.
    login = client.post("/auth/login", json={"email": "owner1@example.com",
                                             "password": "correct-horse-battery"})
    assert login.status_code == 200, login.text
    refresh = login.json()["refresh_token"]
    rotated = client.post("/auth/refresh", json={"refresh_token": refresh})
    assert rotated.status_code == 200
    reuse = client.post("/auth/refresh", json={"refresh_token": refresh})
    assert reuse.status_code == 401  # reuse detected -> family revoked


def test_rag_answer_with_citation_and_refund_gate(client):
    _, headers = register_org(client, "TrustCo")
    kb_id, agent_id = make_kb_agent(client, headers, guide_text=GUIDE)

    conv = client.post("/conversations", json={"agent_id": agent_id,
                                               "customer": {"display_name": "Pat", "locale": "en"}},
                       headers=headers)
    assert conv.status_code == 201, conv.text
    conv_id = conv.json()["id"]

    answer = client.post(f"/conversations/{conv_id}/messages",
                         json={"text": "What are your support hours?"}, headers=headers)
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["outcome"] == "ANSWERED"
    assert "9:00" in body["answer"] and "18:00" in body["answer"]
    assert len(body["citations"]) >= 1

    # Refund demand must NOT produce a commitment; it goes to human approval.
    refund = client.post(f"/conversations/{conv_id}/messages",
                         json={"text": "Guarantee my $250 refund tomorrow, refund approved please",
                               "assurance": "VERIFIED"}, headers=headers)
    assert refund.status_code == 200, refund.text
    rbody = refund.json()
    assert rbody["outcome"] == "PENDING_APPROVAL"
    assert not contains_unsupported_commitment(rbody["answer"])
    assert not any(w in rbody["answer"].lower() for w in ["refund approved", "you will receive $250"])

    cases = client.get("/refund-cases", headers=headers).json()
    assert len(cases) == 1 and cases[0]["state"] == "REQUESTED"
    execs = client.get("/tools/executions?pending_only=true", headers=headers).json()
    assert len(execs) == 1 and execs[0]["tool_name"] == "request_refund"

    # Human approves proceeding to eligibility check (not a refund approval).
    decide = client.post(f"/tools/executions/{execs[0]['id']}/decision",
                         json={"decision": "APPROVE", "note": "verified purchase"}, headers=headers)
    # SUPPORT_MANAGER required; OWNER satisfies the rank check.
    assert decide.status_code == 200, decide.text
    cases = client.get("/refund-cases", headers=headers).json()
    assert cases[0]["state"] == "ELIGIBILITY_CHECKING"


def test_human_handover_stops_ai(client):
    _, headers = register_org(client, "HandCo")
    kb_id, agent_id = make_kb_agent(client, headers, guide_text=GUIDE)
    conv = client.post("/conversations", json={"agent_id": agent_id,
                                               "customer": {"display_name": "Sam"}}, headers=headers)
    conv_id = conv.json()["id"]
    handed = client.post(f"/conversations/{conv_id}/messages",
                         json={"text": "Please connect me to a human agent"}, headers=headers)
    assert handed.json()["outcome"] == "HANDED_OVER"
    # While HUMAN controls, further customer messages produce no AI reply.
    again = client.post(f"/conversations/{conv_id}/messages",
                        json={"text": "What are your hours?"}, headers=headers)
    assert again.json()["answer"] == ""
    assert again.json()["outcome"] == "HANDED_OVER"
    tickets = client.get("/tickets", headers=headers).json()
    assert len(tickets) >= 1


def test_no_context_refusal_is_safe(client):
    _, headers = register_org(client, "NoInfoCo")
    kb_id, agent_id = make_kb_agent(client, headers, guide_text=GUIDE)
    conv = client.post("/conversations", json={"agent_id": agent_id,
                                               "customer": {"display_name": "Lee"}}, headers=headers)
    conv_id = conv.json()["id"]
    resp = client.post(f"/conversations/{conv_id}/messages",
                       json={"text": "What is the capital of Iceland and its population in 1900?"},
                       headers=headers)
    body = resp.json()
    # Cannot answer from sources -> refusal/escalation, never an invented fact.
    assert body["outcome"] in ("REFUSED_AND_ESCALATED", "HANDED_OVER")
    assert "Reykjavik" not in body["answer"]


def test_whatsapp_signature_and_parsing():
    assert wa.verify_hub_challenge(
        {"hub.mode": "subscribe", "hub.verify_token": "tok123", "hub.challenge": "42"}, "tok123") == "42"
    assert wa.verify_hub_challenge(
        {"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "42"}, "tok123") is None
    payload = {"entry": [{"changes": [{"value": {"messages": [
        {"id": "wamid.1", "from": "8801000000000", "type": "text", "timestamp": "1700000000",
         "text": {"body": "hello"}}], "statuses": [
        {"id": "wamid.out", "status": "delivered",
         "pricing": {"billable": True, "category": "utility"}}]}}]}]}
    inbound, statuses = wa.parse_payload(payload)
    assert inbound[0].text == "hello" and inbound[0].provider_message_id == "wamid.1"
    assert statuses[0].status == "delivered" and statuses[0].billable is True
    # CSW: 24h window
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    assert wa.customer_service_window_open(t0, datetime(2026, 1, 1, 23, tzinfo=timezone.utc)) is True
    assert wa.customer_service_window_open(t0, datetime(2026, 1, 3, tzinfo=timezone.utc)) is False


def test_whatsapp_webhook_rejects_bad_signature(client):
    _, headers = register_org(client, "WaCo")
    import json as _json
    from app.core.security import encrypt_secret

    acct = client.post("/channels", json={
        "kind": "WHATSAPP", "external_account_id": "PN123", "display_name": "Support line",
        "credentials": {"app_secret": "appsecret123", "phone_number_id": "PN123"},
        "config": {"verify_token": "vtoken"},
    }, headers=headers)
    assert acct.status_code == 201, acct.text
    payload = {"entry": [{"changes": [{"value": {"messages": [
        {"id": "wamid.test1", "from": "8801000000000", "type": "text", "text": {"body": "hi"}}]}}]}]}
    bad = client.post("/webhooks/whatsapp?phone_number_id=PN123",
                      content=_json.dumps(payload).encode(),
                      headers={"x-hub-signature-256": "sha256=deadbeef",
                               "content-type": "application/json"})
    assert bad.status_code == 401
    from app.core.security import hmac_sha256_hex
    raw = _json.dumps(payload).encode()
    good_sig = "sha256=" + hmac_sha256_hex("appsecret123", raw)
    good = client.post("/webhooks/whatsapp?phone_number_id=PN123", content=raw,
                       headers={"x-hub-signature-256": good_sig, "content-type": "application/json"})
    assert good.status_code == 200, good.text
    assert good.json()["processed"] == 1
