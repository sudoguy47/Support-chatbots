from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import Principal, audit, get_principal, require_role
from app.core.security import (
    constant_time_eq,
    decrypt_secret,
    encrypt_secret,
    hmac_sha256_hex,
)
from app.db.models import (
    Channel,
    ChannelAccount,
    ChannelIdentity,
    Conversation,
    Customer,
    Delivery,
    Message,
    WebhookEvent,
)
from app.db.session import get_db
from app.domain import whatsapp as wa
from app.routes.agents import get_published_version
from app.routes.conversations import create_conversation_record
from app.services.chat import process_turn

router = APIRouter(tags=["channels"])


class ChannelIn(BaseModel):
    kind: str
    external_account_id: str = ""
    display_name: str = ""
    credentials: dict = {}  # plaintext over TLS; stored encrypted
    config: dict = {}


def _account_out(a: ChannelAccount) -> dict:
    # Never return credentials to the frontend.
    return {"id": a.id, "channel_id": a.channel_id, "kind": None,
            "external_account_id": a.external_account_id, "display_name": a.display_name,
            "status": a.status, "config": {k: v for k, v in (a.config or {}).items()
                                           if "secret" not in k.lower() and "token" not in k.lower()},
            "last_error": a.last_error, "created_at": a.created_at}


@router.post("/channels", status_code=201)
async def create_channel(body: ChannelIn, principal: Principal = Depends(require_role("ADMIN")),
                         db: AsyncSession = Depends(get_db)):
    channel = Channel(organization_id=principal.organization_id, kind=body.kind.upper())
    db.add(channel)
    await db.flush()
    # Secrets (incl. WhatsApp verify_token/app_secret) live ONLY in encrypted
    # credentials — never in plaintext config (audit F-06).
    credentials = dict(body.credentials or {})
    config = dict(body.config or {})
    if "verify_token" in config:
        credentials.setdefault("verify_token", config.pop("verify_token"))
    account = ChannelAccount(
        organization_id=principal.organization_id, channel_id=channel.id,
        external_account_id=body.external_account_id, display_name=body.display_name,
        credentials_enc=encrypt_secret(json.dumps(credentials)) if credentials else "",
        config=config, status="CONNECTED" if credentials else "DISCONNECTED",
    )
    db.add(account)
    await audit(db, organization_id=principal.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="channel.created", entity_type="channel_account", entity_id=account.id)
    await db.commit()
    await db.refresh(account)
    out = _account_out(account)
    out["kind"] = body.kind.upper()
    return out


@router.get("/channels")
async def list_channels(principal: Principal = Depends(get_principal), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(ChannelAccount).where(
        ChannelAccount.organization_id == principal.organization_id))).scalars().all()
    out = []
    for a in rows:
        ch = await db.get(Channel, a.channel_id)
        item = _account_out(a)
        item["kind"] = ch.kind if ch else None
        out.append(item)
    return out


async def _resolve_account_by_phone(db: AsyncSession, phone_number_id: str) -> ChannelAccount | None:
    rows = (await db.execute(select(ChannelAccount).where(
        ChannelAccount.external_account_id == phone_number_id))).scalars().all()
    for a in rows:
        ch = await db.get(Channel, a.channel_id)
        if ch and ch.kind == "WHATSAPP":
            return a
    return None


@router.get("/webhooks/whatsapp")
async def whatsapp_verify(request: Request, db: AsyncSession = Depends(get_db)):
    params = dict(request.query_params)
    # Resolve verify token: env fallback, else per-account config hash is compared in operators' setups.
    expected = get_settings().whatsapp_verify_token
    challenge = wa.verify_hub_challenge(params, expected) if expected else None
    if challenge is None:
        # Per-account tokens live in encrypted credentials; legacy plaintext
        # config tokens are still honoured read-only for migration.
        accounts = (await db.execute(select(ChannelAccount))).scalars().all()
        for a in accounts:
            creds = json.loads(decrypt_secret(a.credentials_enc) or "{}") if a.credentials_enc else {}
            token = creds.get("verify_token") or (a.config or {}).get("verify_token")
            if token:
                challenge = wa.verify_hub_challenge(params, token)
                if challenge is not None:
                    break
    if challenge is None:
        return PlainTextResponse("verification failed", status_code=403)
    return PlainTextResponse(challenge, status_code=200)


@router.post("/webhooks/whatsapp")
async def whatsapp_webhook(request: Request, db: AsyncSession = Depends(get_db),
                           phone_number_id: str = Query("")):
    raw = await request.body()
    settings = get_settings()
    signature = request.headers.get("x-hub-signature-256", "")
    # Resolve account + app secret
    account = await _resolve_account_by_phone(db, phone_number_id) if phone_number_id else None
    app_secret = settings.whatsapp_app_secret
    if account:
        creds = json.loads(decrypt_secret(account.credentials_enc) or "{}") if account.credentials_enc else {}
        app_secret = creds.get("app_secret", app_secret)
    # Fail CLOSED (audit F-05): without a configured app secret we cannot verify
    # Meta signatures, so unsigned webhooks are rejected — never processed.
    if not app_secret:
        event = WebhookEvent(organization_id=account.organization_id if account else None,
                             channel_account_id=account.id if account else None,
                             signature_valid=False, payload_hash=hashlib.sha256(raw).hexdigest(),
                             raw_payload={}, process_status="FAILED",
                             error_detail="WhatsApp app secret not configured; rejecting unverifiable webhook")
        db.add(event)
        await db.commit()
        raise HTTPException(503, "Webhook app secret not configured")
    signature_valid = False
    expected = "sha256=" + hmac_sha256_hex(app_secret, raw)
    signature_valid = constant_time_eq(signature, expected)
    if not signature_valid:
        # Loud failure: record and reject. Never silent-drop.
        event = WebhookEvent(organization_id=account.organization_id if account else None,
                             channel_account_id=account.id if account else None,
                             signature_valid=False, payload_hash=hashlib.sha256(raw).hexdigest(),
                             raw_payload={}, process_status="FAILED",
                             error_detail="Invalid X-Hub-Signature-256")
        db.add(event)
        await db.commit()
        raise HTTPException(401, "Invalid webhook signature")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        raise HTTPException(400, "Invalid JSON payload")
    _, statuses = wa.parse_payload(payload)
    inbound, _ = wa.parse_payload(payload)
    # Record the raw event once per provider payload (first message id as representative key;
    # per-message dedup happens below on the canonical unique constraint where present).
    event = WebhookEvent(
        organization_id=account.organization_id if account else None,
        channel_account_id=account.id if account else None,
        provider_event_id=inbound[0].provider_message_id if inbound else (statuses[0].provider_message_id if statuses else None),
        signature_valid=signature_valid,
        payload_hash=hashlib.sha256(raw).hexdigest(), raw_payload=payload,
        process_status="RECEIVED")
    db.add(event)
    await db.flush()

    # Status updates update deliveries verbatim (incl. pricing fields).
    for st in statuses:
        delivery = (await db.execute(select(Delivery).where(
            Delivery.provider_message_id == st.provider_message_id))).scalars().first()
        if delivery:
            delivery.status = st.status.upper()
            delivery.pricing_category = st.pricing_category
            delivery.billable = st.billable
    await db.flush()

    if account is None:
        event.process_status = "FAILED"
        event.error_detail = "No WhatsApp channel account matched phone_number_id"
        await db.commit()
        return {"received": True, "processed": 0, "note": "account not resolved"}

    creds = json.loads(decrypt_secret(account.credentials_enc) or "{}") if account.credentials_enc else {}
    agent_id = (account.config or {}).get("agent_id")
    version = await get_published_version(db, agent_id) if agent_id else None

    processed = 0
    for msg in inbound:
        # Idempotency: skip if this wamid already became a message.
        existing = (await db.execute(select(Message).where(
            Message.channel_message_id == msg.provider_message_id,
            Message.organization_id == account.organization_id))).scalar_one_or_none()
        if existing:
            continue
        identity = (await db.execute(select(ChannelIdentity).where(
            ChannelIdentity.organization_id == account.organization_id,
            ChannelIdentity.channel_type == "WHATSAPP",
            ChannelIdentity.external_id == msg.from_wa_id))).scalar_one_or_none()
        if identity:
            customer = await db.get(Customer, identity.customer_id)
        else:
            customer = Customer(organization_id=account.organization_id,
                                display_name=f"WhatsApp user {msg.from_wa_id[-4:]}", locale="en")
            db.add(customer)
            await db.flush()
            db.add(ChannelIdentity(organization_id=account.organization_id, customer_id=customer.id,
                                   channel_type="WHATSAPP", external_id=msg.from_wa_id))
        # Reuse latest non-closed conversation for this customer+agent, else create.
        conv = (await db.execute(select(Conversation).where(
            Conversation.organization_id == account.organization_id,
            Conversation.customer_id == customer.id,
            Conversation.state.notin_(["CLOSED"]),
        ).order_by(Conversation.created_at.desc()).limit(1))).scalars().first()
        if conv is None:
            conv = await create_conversation_record(db, org_id=account.organization_id, customer=customer,
                                                    agent_id=agent_id, channel_id=account.channel_id,
                                                    channel_type="WHATSAPP")
        result = await process_turn(db, conv, msg.text or f"[{msg.type} message]",
                                    assurance="CHANNEL_VERIFIED", agent_version=version)
        if result.message:
            result.message.channel_message_id = msg.provider_message_id
        processed += 1

        # Deliver reply respecting CSW (CHANNEL §5.3): free-form inside 24h, else mapped template only.
        if result.answer and conv.control != "HUMAN":
            now = datetime.now(timezone.utc)
            last_inbound = msg.timestamp or now
            delivery = Delivery(organization_id=account.organization_id,
                                message_id=result.message.id if result.message else "",
                                channel_account_id=account.id, status="QUEUED")
            db.add(delivery)
            token = creds.get("access_token", "")
            pnid = creds.get("phone_number_id", account.external_account_id)
            if not token:
                delivery.status = "FAILED"
                delivery.last_error = "WhatsApp access token not configured"
            elif wa.customer_service_window_open(last_inbound, now):
                try:
                    resp = await wa.send_text(access_token=token, phone_number_id=pnid,
                                              to_wa_id=msg.from_wa_id, text=result.answer)
                    delivery.provider_message_id = ((resp.get("messages") or [{}])[0].get("id"))
                    delivery.status = "SENT"
                except Exception as exc:
                    delivery.status = "FAILED"
                    delivery.last_error = str(exc)[:500]
            else:
                template_name = (account.config or {}).get("utility_template_name")
                if template_name:
                    try:
                        resp = await wa.send_template(access_token=token, phone_number_id=pnid,
                                                      to_wa_id=msg.from_wa_id, template_name=template_name,
                                                      variables=[result.answer[:200]])
                        delivery.provider_message_id = ((resp.get("messages") or [{}])[0].get("id"))
                        delivery.status = "SENT"
                        delivery.pricing_category = "utility"
                    except Exception as exc:
                        delivery.status = "FAILED"
                        delivery.last_error = str(exc)[:500]
                else:
                    delivery.status = "FAILED"
                    delivery.last_error = "Customer service window closed and no approved utility template mapped"
    event.process_status = "PROCESSED"
    await db.commit()
    return {"received": True, "processed": processed, "signature_valid": signature_valid}


@router.get("/channels/whatsapp/diagnostics")
async def whatsapp_diagnostics(principal: Principal = Depends(require_role("ADMIN")),
                               db: AsyncSession = Depends(get_db)):
    events = (await db.execute(select(WebhookEvent).where(
        WebhookEvent.organization_id == principal.organization_id)
        .order_by(WebhookEvent.created_at.desc()).limit(20))).scalars().all()
    accounts = (await db.execute(select(ChannelAccount).where(
        ChannelAccount.organization_id == principal.organization_id))).scalars().all()
    return {
        "accounts": [{"id": a.id, "external_account_id": a.external_account_id, "status": a.status,
                      "has_credentials": bool(a.credentials_enc)} for a in accounts],
        "recent_webhooks": [{"id": e.id, "provider_event_id": e.provider_event_id,
                             "signature_valid": e.signature_valid, "status": e.process_status,
                             "error_detail": e.error_detail, "received_at": e.created_at} for e in events],
    }
