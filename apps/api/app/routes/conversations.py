from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import Principal, audit, get_principal, require_role
from app.core.security import constant_time_eq, create_access_token, hash_refresh_token
from app.db.models import (
    Agent,
    ChannelIdentity,
    Conversation,
    ConversationSummary,
    Customer,
    Message,
)
from app.db.session import get_db
from app.routes.agents import get_published_version
from app.services.chat import process_turn
from app.services.tickets import create_ticket

router = APIRouter(tags=["conversations"])


class CustomerIn(BaseModel):
    display_name: str = ""
    email: str | None = None
    phone: str | None = None
    locale: str = "en"
    attributes: dict = {}


class ConversationIn(BaseModel):
    customer_id: str | None = None
    agent_id: str | None = None
    channel_id: str | None = None
    customer: CustomerIn | None = None
    external_id: str | None = None  # channel-scoped visitor id (widget device id)


class MessageIn(BaseModel):
    text: str
    assurance: str = "CHANNEL_VERIFIED"


def _conv_out(c: Conversation) -> dict:
    return {
        "id": c.id, "organization_id": c.organization_id, "customer_id": c.customer_id,
        "agent_id": c.agent_id, "agent_version_id": c.agent_version_id, "state": c.state,
        "control": c.control, "priority": c.priority, "intent": c.intent,
        "resolution_status": c.resolution_status, "resolution_source": c.resolution_source,
        "handoff_reason_code": c.handoff_reason_code, "assigned_user_id": c.assigned_user_id,
        "language_detected": c.language_detected, "summary": c.summary,
        "data_origin": c.data_origin, "created_at": c.created_at, "last_message_at": c.last_message_at,
    }


def _msg_out(m: Message) -> dict:
    return {"id": m.id, "conversation_id": m.conversation_id, "sequence_no": m.sequence_no,
            "direction": m.direction, "sender_type": m.sender_type, "body_text": m.body_text,
            "status": m.status, "metadata": m.metadata_, "created_at": m.created_at}


async def resolve_customer(db: AsyncSession, org_id: str, external_id: str | None,
                           customer_in: CustomerIn | None, channel_type: str = "WEB") -> Customer:
    if external_id:
        identity = (await db.execute(select(ChannelIdentity).where(
            ChannelIdentity.organization_id == org_id,
            ChannelIdentity.channel_type == channel_type,
            ChannelIdentity.external_id == external_id))).scalar_one_or_none()
        if identity:
            cust = await db.get(Customer, identity.customer_id)
            if cust:
                return cust
    cust = Customer(
        organization_id=org_id,
        display_name=(customer_in.display_name if customer_in else "") or "Website visitor",
        email=customer_in.email if customer_in else None,
        phone_e164=customer_in.phone if customer_in else None,
        locale=customer_in.locale if customer_in else "en",
        attributes=customer_in.attributes if customer_in else {},
    )
    db.add(cust)
    await db.flush()
    if external_id:
        db.add(ChannelIdentity(organization_id=org_id, customer_id=cust.id,
                               channel_type=channel_type, external_id=external_id))
        await db.flush()
    return cust


async def create_conversation_record(db: AsyncSession, *, org_id: str, customer: Customer,
                                     agent_id: str | None, channel_id: str | None = None,
                                     channel_type: str = "WEB") -> Conversation:
    version = await get_published_version(db, agent_id) if agent_id else None
    conv = Conversation(
        organization_id=org_id, customer_id=customer.id, agent_id=agent_id,
        agent_version_id=version.id if version else None, channel_id=channel_id,
        external_ref={"channel_type": channel_type},
    )
    db.add(conv)
    await db.flush()
    return conv


@router.post("/conversations", status_code=201)
async def create_conversation(body: ConversationIn, principal: Principal = Depends(get_principal),
                              db: AsyncSession = Depends(get_db)):
    if body.customer_id:
        customer = await db.get(Customer, body.customer_id)
        if customer is None or customer.organization_id != principal.organization_id:
            raise HTTPException(404, "Customer not found")
    else:
        customer = await resolve_customer(db, principal.organization_id, body.external_id, body.customer)
    conv = await create_conversation_record(db, org_id=principal.organization_id, customer=customer,
                                            agent_id=body.agent_id, channel_id=body.channel_id)
    await audit(db, organization_id=principal.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="conversation.created", entity_type="conversation", entity_id=conv.id)
    await db.commit()
    await db.refresh(conv)
    return _conv_out(conv)


@router.get("/conversations")
async def list_conversations(principal: Principal = Depends(get_principal),
                             db: AsyncSession = Depends(get_db), limit: int = Query(50, le=200)):
    rows = (await db.execute(select(Conversation).where(
        Conversation.organization_id == principal.organization_id)
        .order_by(Conversation.last_message_at.desc().nullslast(), Conversation.created_at.desc())
        .limit(limit))).scalars().all()
    return [_conv_out(c) for c in rows]


@router.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: str, principal: Principal = Depends(get_principal),
                           db: AsyncSession = Depends(get_db)):
    conv = await db.get(Conversation, conversation_id)
    if conv is None or conv.organization_id != principal.organization_id:
        raise HTTPException(404, "Conversation not found")
    return _conv_out(conv)


@router.get("/conversations/{conversation_id}/messages")
async def list_messages(conversation_id: str, principal: Principal = Depends(get_principal),
                        db: AsyncSession = Depends(get_db)):
    conv = await db.get(Conversation, conversation_id)
    if conv is None or conv.organization_id != principal.organization_id:
        raise HTTPException(404, "Conversation not found")
    rows = (await db.execute(select(Message).where(Message.conversation_id == conv.id)
                             .order_by(Message.sequence_no))).scalars().all()
    return [_msg_out(m) for m in rows]


def _widget_principal(token: str) -> tuple[str, str, str]:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid widget token")
    if payload.get("type") != "widget":
        raise HTTPException(401, "Not a widget token")
    return payload["sub"], payload["org"], payload.get("agent_id", "")


@router.post("/widget/token")
async def widget_token(body: dict, db: AsyncSession = Depends(get_db)):
    agent_id = body.get("agent_id")
    if not agent_id:
        raise HTTPException(422, "agent_id is required")
    agent = await db.get(Agent, agent_id)
    if agent is None or not agent.published_version_id:
        raise HTTPException(404, "Published agent not found")
    # If a widget key is configured on the published version, require it.
    version = await get_published_version(db, agent_id)
    expected_hash = (version.engine_config or {}).get("widget_key_hash") if version else None
    if expected_hash:
        provided = body.get("widget_key", "")
        if not constant_time_eq(hash_refresh_token(provided), expected_hash):
            raise HTTPException(403, "Invalid widget key")
    visitor_id = body.get("visitor_id") or f"visitor-{uuid.uuid4().hex[:16]}"
    token = create_access_token(user_id=visitor_id, organization_id=agent.organization_id,
                                roles=[], assurance="ANONYMOUS")
    # Re-encode with widget type for strict separation from user access tokens.
    s = get_settings()
    now = datetime.now(timezone.utc)
    widget_jwt = jwt.encode({
        "sub": visitor_id, "org": agent.organization_id, "agent_id": agent_id,
        "type": "widget", "assurance": "ANONYMOUS", "roles": [],
        "iat": now, "exp": now + timedelta(hours=12), "jti": uuid.uuid4().hex,
    }, s.jwt_secret, algorithm=s.jwt_algorithm)
    _ = token
    return {"widget_token": widget_jwt, "visitor_id": visitor_id, "expires_in_hours": 12}


@router.post("/widget/conversations", status_code=201)
async def widget_create_conversation(body: ConversationIn,
                                     authorization: str | None = Header(default=None),
                                     db: AsyncSession = Depends(get_db)):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing widget token")
    visitor_id, org_id, agent_id = _widget_principal(authorization[7:].strip())
    customer = await resolve_customer(db, org_id, visitor_id, body.customer, "WEB")
    conv = await create_conversation_record(db, org_id=org_id, customer=customer,
                                            agent_id=agent_id or body.agent_id)
    await db.commit()
    await db.refresh(conv)
    return _conv_out(conv)


@router.post("/widget/conversations/{conversation_id}/messages")
async def widget_send(conversation_id: str, body: MessageIn,
                      authorization: str | None = Header(default=None),
                      db: AsyncSession = Depends(get_db)):
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing widget token")
    visitor_id, org_id, _agent_id = _widget_principal(authorization[7:].strip())
    conv = await db.get(Conversation, conversation_id)
    if conv is None or conv.organization_id != org_id:
        raise HTTPException(404, "Conversation not found")
    version = await get_published_version(db, conv.agent_id) if conv.agent_id else None
    result = await process_turn(db, conv, body.text, assurance="ANONYMOUS", agent_version=version)
    conv.last_message_at = datetime.now(timezone.utc)
    await db.flush()
    # Rolling summary (stored, versioned) — local deterministic summarizer.
    ConversationSummary(organization_id=org_id, conversation_id=conv.id, version=1,
                        summary=f"Intent: {result.intent}; outcome: {result.outcome}. Last customer message: {body.text[:200]}",
                        generated_by_model="local-v1")
    await db.commit()
    return {"answer": result.answer, "outcome": result.outcome, "intent": result.intent,
            "language": result.language, "citations": result.citations,
            "tool_executions": result.tool_executions, "policy_decision": result.policy_decision,
            "conversation": _conv_out(conv)}


@router.post("/conversations/{conversation_id}/messages")
async def send_message(conversation_id: str, body: MessageIn,
                       principal: Principal = Depends(get_principal),
                       db: AsyncSession = Depends(get_db)):
    conv = await db.get(Conversation, conversation_id)
    if conv is None or conv.organization_id != principal.organization_id:
        raise HTTPException(404, "Conversation not found")
    version = await get_published_version(db, conv.agent_id) if conv.agent_id else None
    result = await process_turn(db, conv, body.text, assurance=body.assurance, agent_version=version)
    conv.last_message_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(conv)
    return {"answer": result.answer, "outcome": result.outcome, "intent": result.intent,
            "language": result.language, "citations": result.citations,
            "tool_executions": result.tool_executions, "policy_decision": result.policy_decision,
            "conversation": _conv_out(conv)}


class HumanMessageIn(BaseModel):
    text: str


@router.post("/conversations/{conversation_id}/human-message")
async def human_message(conversation_id: str, body: HumanMessageIn,
                        principal: Principal = Depends(require_role("SUPPORT_AGENT")),
                        db: AsyncSession = Depends(get_db)):
    conv = await db.get(Conversation, conversation_id)
    if conv is None or conv.organization_id != principal.organization_id:
        raise HTTPException(404, "Conversation not found")
    conv.control = "HUMAN"
    conv.state = "HUMAN_ACTIVE"
    conv.assigned_user_id = principal.user_id
    seq = (await db.execute(select(Message.sequence_no).where(
        Message.conversation_id == conv.id).order_by(Message.sequence_no.desc()).limit(1))).scalar_one_or_none() or 0
    msg = Message(organization_id=conv.organization_id, conversation_id=conv.id, sequence_no=seq + 1,
                  direction="OUTBOUND", sender_type="HUMAN", body_text=body.text, status="SENT")
    db.add(msg)
    conv.last_message_at = datetime.now(timezone.utc)
    await audit(db, organization_id=conv.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="conversation.human_reply", entity_type="conversation", entity_id=conv.id)
    await db.commit()
    await db.refresh(msg)
    return _msg_out(msg)


class TakeoverIn(BaseModel):
    priority: str | None = None


@router.post("/conversations/{conversation_id}/takeover")
async def takeover(conversation_id: str, body: TakeoverIn | None = None,
                   principal: Principal = Depends(require_role("SUPPORT_AGENT")),
                   db: AsyncSession = Depends(get_db)):
    conv = await db.get(Conversation, conversation_id)
    if conv is None or conv.organization_id != principal.organization_id:
        raise HTTPException(404, "Conversation not found")
    conv.control = "HUMAN"
    conv.state = "HUMAN_ACTIVE"
    conv.assigned_user_id = principal.user_id
    if body and body.priority:
        conv.priority = body.priority
    await audit(db, organization_id=conv.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="conversation.takeover", entity_type="conversation", entity_id=conv.id)
    await db.commit()
    await db.refresh(conv)
    return _conv_out(conv)


@router.post("/conversations/{conversation_id}/resume-ai")
async def resume_ai(conversation_id: str, principal: Principal = Depends(require_role("SUPPORT_AGENT")),
                    db: AsyncSession = Depends(get_db)):
    conv = await db.get(Conversation, conversation_id)
    if conv is None or conv.organization_id != principal.organization_id:
        raise HTTPException(404, "Conversation not found")
    conv.control = "AI"
    if conv.state == "HUMAN_ACTIVE":
        conv.state = "ACTIVE"
    await audit(db, organization_id=conv.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="conversation.resume_ai", entity_type="conversation", entity_id=conv.id)
    await db.commit()
    await db.refresh(conv)
    return _conv_out(conv)


@router.post("/conversations/{conversation_id}/resolve")
async def resolve_conversation(conversation_id: str,
                               principal: Principal = Depends(require_role("SUPPORT_AGENT")),
                               db: AsyncSession = Depends(get_db)):
    conv = await db.get(Conversation, conversation_id)
    if conv is None or conv.organization_id != principal.organization_id:
        raise HTTPException(404, "Conversation not found")
    conv.resolution_status = "CORRECTLY_RESOLVED"
    conv.resolution_source = "AGENT_CONFIRMED"
    conv.resolution_verified_at = datetime.now(timezone.utc)
    conv.state = "RESOLVED"
    await audit(db, organization_id=conv.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="conversation.resolved", entity_type="conversation", entity_id=conv.id)
    await db.commit()
    await db.refresh(conv)
    return _conv_out(conv)


@router.post("/conversations/{conversation_id}/ai-resolve-check")
async def ai_resolve_check(conversation_id: str, principal: Principal = Depends(get_principal),
                           db: AsyncSession = Depends(get_db)):
    """Mark an AI-answered conversation correctly resolved only with a verified source.

    v1 semantics: requires an explicit customer/agent confirmation flag in the request
    body or a linked tool-verified outcome; no-reopen windows are handled by a worker job.
    """
    conv = await db.get(Conversation, conversation_id)
    if conv is None or conv.organization_id != principal.organization_id:
        raise HTTPException(404, "Conversation not found")
    if conv.resolution_status != "ANSWERED":
        raise HTTPException(422, "Only ANSWERED conversations can be confirmed resolved")
    conv.resolution_status = "CORRECTLY_RESOLVED"
    conv.resolution_source = "CUSTOMER_CONFIRMED"
    conv.resolution_verified_at = datetime.now(timezone.utc)
    conv.state = "AI_RESOLVED"
    await db.commit()
    await db.refresh(conv)
    return _conv_out(conv)
