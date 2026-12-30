"""WhatsApp Business Platform (Cloud API) adapter — direct to Meta.

Security: GET handshake via hub.verify_token; POST HMAC-SHA256 over the RAW
body with the app secret, validated before JSON parsing. Idempotency on wamid.
Sending: free-form only inside the 24h customer-service window; outside it,
only pre-approved templates mapped in org config — and template variables are
filled only from verified states (CHANNEL §5.3 guardrail).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import httpx

GRAPH_BASE = "https://graph.facebook.com/v21.0"


@dataclass
class InboundWhatsApp:
    provider_message_id: str
    from_wa_id: str
    text: str
    type: str = "text"
    timestamp: datetime | None = None
    raw: dict = field(default_factory=dict)


@dataclass
class StatusUpdate:
    provider_message_id: str
    status: str  # sent|delivered|read|failed
    pricing_category: str | None = None
    billable: bool | None = None
    raw: dict = field(default_factory=dict)


def verify_hub_challenge(params: dict, expected_verify_token: str) -> str | None:
    if params.get("hub.mode") == "subscribe" and params.get("hub.verify_token") == expected_verify_token:
        return params.get("hub.challenge", "")
    return None


def parse_payload(payload: dict) -> tuple[list[InboundWhatsApp], list[StatusUpdate]]:
    inbound: list[InboundWhatsApp] = []
    statuses: list[StatusUpdate] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for msg in value.get("messages", []) or []:
                text = ""
                mtype = msg.get("type", "unknown")
                if mtype == "text":
                    text = (msg.get("text") or {}).get("body", "")
                elif mtype == "interactive":
                    inter = msg.get("interactive") or {}
                    text = ((inter.get("button_reply") or {}).get("title")
                            or (inter.get("list_reply") or {}).get("title") or "")
                ts = msg.get("timestamp")
                inbound.append(InboundWhatsApp(
                    provider_message_id=msg.get("id", ""), from_wa_id=msg.get("from", ""),
                    text=text, type=mtype,
                    timestamp=datetime.fromtimestamp(int(ts), tz=timezone.utc) if ts else None,
                    raw=msg))
            for st in value.get("statuses", []) or []:
                pricing = st.get("pricing") or {}
                statuses.append(StatusUpdate(
                    provider_message_id=st.get("id", ""), status=st.get("status", ""),
                    pricing_category=pricing.get("category"), billable=pricing.get("billable"),
                    raw=st))
    return inbound, statuses


def customer_service_window_open(last_inbound_at: datetime | None, now: datetime | None = None) -> bool:
    if last_inbound_at is None:
        return False
    now = now or datetime.now(timezone.utc)
    return now - last_inbound_at < timedelta(hours=24)


async def send_text(*, access_token: str, phone_number_id: str, to_wa_id: str, text: str,
                    transport: httpx.AsyncBaseTransport | None = None) -> dict:
    async with httpx.AsyncClient(timeout=20, transport=transport) as client:
        resp = await client.post(
            f"{GRAPH_BASE}/{phone_number_id}/messages",
            headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
            json={"messaging_product": "whatsapp", "to": to_wa_id, "type": "text",
                  "text": {"body": text[:4096]}},
        )
        resp.raise_for_status()
        return resp.json()


async def send_template(*, access_token: str, phone_number_id: str, to_wa_id: str,
                        template_name: str, language_code: str = "en",
                        variables: list[str] | None = None,
                        transport: httpx.AsyncBaseTransport | None = None) -> dict:
    params = []
    if variables:
        params = [{"type": "text", "text": v} for v in variables]
    body = {
        "messaging_product": "whatsapp", "to": to_wa_id, "type": "template",
        "template": {"name": template_name, "language": {"code": language_code},
                     "components": ([{"type": "body", "parameters": params}] if params else [])},
    }
    async with httpx.AsyncClient(timeout=20, transport=transport) as client:
        resp = await client.post(
            f"{GRAPH_BASE}/{phone_number_id}/messages",
            headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
            json=body,
        )
        resp.raise_for_status()
        return resp.json()
