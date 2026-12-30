"""SQLAlchemy 2 models — Postgres is the system of record (DATABASE_DESIGN.md).

Every tenant-owned table carries organization_id. Repositories/services always
filter by the principal's org; client-supplied org ids are never trusted.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


def _id() -> Mapped[str]:
    return mapped_column(String(36), primary_key=True, default=_uuid)


# ---------------------------------------------------------------- identity
class Organization(Base, TimestampMixin):
    __tablename__ = "organizations"
    id = _id()
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE")
    settings: Mapped[dict] = mapped_column(JSON, default=dict)


class Workspace(Base, TimestampMixin):
    __tablename__ = "workspaces"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(100))
    __table_args__ = (UniqueConstraint("organization_id", "slug"),)


class User(Base, TimestampMixin):
    __tablename__ = "users"
    id = _id()
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(512))
    display_name: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE")
    mfa_secret_enc: Mapped[str | None] = mapped_column(String(512), nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Membership(Base, TimestampMixin):
    __tablename__ = "memberships"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(30), default="VIEWER")  # OWNER|ADMIN|SUPPORT_MANAGER|SUPPORT_AGENT|VIEWER
    __table_args__ = (UniqueConstraint("organization_id", "user_id"),)


class RefreshToken(Base, TimestampMixin):
    __tablename__ = "refresh_tokens"
    id = _id()
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by: Mapped[str | None] = mapped_column(String(36), nullable=True)


# ---------------------------------------------------------------- customers & conversations
class Customer(Base, TimestampMixin):
    __tablename__ = "customers"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    workspace_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    display_name: Mapped[str] = mapped_column(String(200), default="")
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    phone_e164: Mapped[str | None] = mapped_column(String(32), nullable=True)
    locale: Mapped[str] = mapped_column(String(20), default="en")
    attributes: Mapped[dict] = mapped_column(JSON, default=dict)
    merged_into_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class ChannelIdentity(Base, TimestampMixin):
    __tablename__ = "channel_identities"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), index=True)
    channel_type: Mapped[str] = mapped_column(String(30))  # WEB|WHATSAPP|TELEGRAM|EMAIL|API
    external_id: Mapped[str] = mapped_column(String(320))
    __table_args__ = (UniqueConstraint("organization_id", "channel_type", "external_id"),)


class Conversation(Base, TimestampMixin):
    __tablename__ = "conversations"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    workspace_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), index=True)
    channel_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    agent_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    agent_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    state: Mapped[str] = mapped_column(String(40), default="NEW")  # NEW|ACTIVE|AI_RESOLVED|HUMAN_ACTIVE|RESOLVED|CLOSED...
    control: Mapped[str] = mapped_column(String(20), default="AI")  # AI|HUMAN|PAUSED
    assigned_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    priority: Mapped[str] = mapped_column(String(10), default="P3")
    intent: Mapped[str | None] = mapped_column(String(80), nullable=True)
    sentiment_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    external_ref: Mapped[dict] = mapped_column(JSON, default=dict)
    # Answered != correctly resolved (Trustworthy-AI). Resolution requires verified outcome.
    resolution_status: Mapped[str] = mapped_column(String(40), default="OPEN")
    resolution_source: Mapped[str | None] = mapped_column(String(40), nullable=True)
    resolution_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    handoff_reason_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    handoff_reason_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    language_detected: Mapped[str | None] = mapped_column(String(20), nullable=True)
    data_origin: Mapped[str] = mapped_column(String(20), default="REAL")  # REAL|SYNTHETIC|IMPORTED
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Message(Base, TimestampMixin):
    __tablename__ = "messages"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    sequence_no: Mapped[int] = mapped_column(Integer, default=0)
    direction: Mapped[str] = mapped_column(String(20))  # INBOUND|OUTBOUND|INTERNAL
    sender_type: Mapped[str] = mapped_column(String(20))  # CUSTOMER|AI|HUMAN|SYSTEM
    body_text: Mapped[str] = mapped_column(Text, default="")
    body_json: Mapped[dict] = mapped_column(JSON, default=dict)
    channel_message_id: Mapped[str | None] = mapped_column(String(320), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(320), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="SENT")
    metadata_: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class MessageCitation(Base, TimestampMixin):
    __tablename__ = "message_citations"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id"), index=True)
    document_chunk_id: Mapped[str] = mapped_column(String(36), index=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)


class ConversationSummary(Base, TimestampMixin):
    __tablename__ = "conversation_summaries"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    summary: Mapped[str] = mapped_column(Text, default="")
    generated_by_model: Mapped[str] = mapped_column(String(120), default="local")


# ---------------------------------------------------------------- tickets & financial cases
class Ticket(Base, TimestampMixin):
    __tablename__ = "tickets"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    workspace_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(ForeignKey("conversations.id"), nullable=True)
    category: Mapped[str] = mapped_column(String(80), default="general")
    priority: Mapped[str] = mapped_column(String(10), default="P3")
    status: Mapped[str] = mapped_column(String(40), default="OPEN")
    assignee_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    subject: Mapped[str] = mapped_column(String(400), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    related_ref: Mapped[dict] = mapped_column(JSON, default=dict)
    sla_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_response_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reopened_count: Mapped[int] = mapped_column(Integer, default=0)
    data_origin: Mapped[str] = mapped_column(String(20), default="REAL")


class TicketEvent(Base):
    __tablename__ = "ticket_events"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.id"), index=True)
    actor_type: Mapped[str] = mapped_column(String(30), default="SYSTEM")
    actor_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    event_type: Mapped[str] = mapped_column(String(80))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class TicketNote(Base, TimestampMixin):
    __tablename__ = "ticket_notes"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    ticket_id: Mapped[str] = mapped_column(ForeignKey("tickets.id"), index=True)
    author_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    body: Mapped[str] = mapped_column(Text, default="")
    visibility: Mapped[str] = mapped_column(String(20), default="INTERNAL")


class RefundCase(Base, TimestampMixin):
    """Requested != eligible != approved != processed != completed (TOOL §6.3.2)."""
    __tablename__ = "refund_cases"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    ticket_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    order_ref: Mapped[dict] = mapped_column(JSON, default=dict)
    state: Mapped[str] = mapped_column(String(40), default="REQUESTED")
    requested_amount_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    verified_amount_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="")
    eligibility_evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    approved_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    policy_evaluation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    external_ref: Mapped[dict] = mapped_column(JSON, default=dict)
    state_history: Mapped[list] = mapped_column(JSON, default=list)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# ---------------------------------------------------------------- knowledge / RAG
class KnowledgeBase(Base, TimestampMixin):
    __tablename__ = "knowledge_bases"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    embedding_profile_id: Mapped[str] = mapped_column(String(160), default="local-hash-384")
    retrieval_config: Mapped[dict] = mapped_column(JSON, default=dict)


class KnowledgeSource(Base, TimestampMixin):
    __tablename__ = "knowledge_sources"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    knowledge_base_id: Mapped[str] = mapped_column(ForeignKey("knowledge_bases.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30), default="FILE")  # FILE|URL|API_SYNC|TEXT
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE")


class Document(Base, TimestampMixin):
    __tablename__ = "documents"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    knowledge_base_id: Mapped[str] = mapped_column(ForeignKey("knowledge_bases.id"), index=True)
    source_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    title: Mapped[str] = mapped_column(String(400), default="")
    mime_type: Mapped[str] = mapped_column(String(120), default="text/plain")
    object_key: Mapped[str] = mapped_column(String(600), default="")
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(30), default="UPLOADED")
    error_detail: Mapped[str] = mapped_column(Text, default="")
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    extracted_text: Mapped[str] = mapped_column(Text, default="")
    metadata_: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class DocumentChunk(Base, TimestampMixin):
    __tablename__ = "document_chunks"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    knowledge_base_id: Mapped[str] = mapped_column(ForeignKey("knowledge_bases.id"), index=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    chunk_index: Mapped[int] = mapped_column(Integer, default=0)
    parent_chunk_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    section_path: Mapped[str] = mapped_column(String(600), default="")
    page_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text, default="")
    token_count: Mapped[int] = mapped_column(Integer, default=0)
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    qdrant_point_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    index_generation: Mapped[int] = mapped_column(Integer, default=1)
    is_parent: Mapped[bool] = mapped_column(Boolean, default=False)
    metadata_: Mapped[dict] = mapped_column("metadata", JSON, default=dict)


class IngestionJob(Base, TimestampMixin):
    __tablename__ = "ingestion_jobs"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    document_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    kind: Mapped[str] = mapped_column(String(30), default="INGEST")
    status: Mapped[str] = mapped_column(String(30), default="QUEUED")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    temporal_workflow_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    error_detail: Mapped[str] = mapped_column(Text, default="")
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# ---------------------------------------------------------------- agents, policy, tools
class Agent(Base, TimestampMixin):
    __tablename__ = "agents"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    workspace_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    engine: Mapped[str] = mapped_column(String(30), default="NATIVE")  # NATIVE|BOTPRESS|VOICEFLOW
    status: Mapped[str] = mapped_column(String(30), default="DRAFT")
    published_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class AgentVersion(Base, TimestampMixin):
    __tablename__ = "agent_versions"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    system_instructions: Mapped[str] = mapped_column(Text, default="")
    engine_config: Mapped[dict] = mapped_column(JSON, default=dict)
    llm_provider: Mapped[str] = mapped_column(String(60), default="local")
    llm_model: Mapped[str] = mapped_column(String(160), default="")
    temperature: Mapped[float] = mapped_column(Float, default=0.2)
    primary_language: Mapped[str] = mapped_column(String(20), default="en")
    supported_languages: Mapped[list] = mapped_column(JSON, default=list)
    tone: Mapped[str] = mapped_column(String(30), default="PROFESSIONAL")
    brand_tone_config: Mapped[dict] = mapped_column(JSON, default=dict)
    knowledge_base_ids: Mapped[list] = mapped_column(JSON, default=list)
    tool_ids: Mapped[list] = mapped_column(JSON, default=list)
    retrieval_config: Mapped[dict] = mapped_column(JSON, default=dict)
    handoff_policy: Mapped[dict] = mapped_column(JSON, default=dict)
    refusal_policy: Mapped[dict] = mapped_column(JSON, default=dict)
    safety_rules: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    __table_args__ = (UniqueConstraint("agent_id", "version"),)


class Policy(Base, TimestampMixin):
    __tablename__ = "policies"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    workspace_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    name: Mapped[str] = mapped_column(String(200), default="default")
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE")
    rules: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (UniqueConstraint("organization_id", "name", "version"),)


class PolicyEvaluation(Base):
    __tablename__ = "policy_evaluations"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    message_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    tool_execution_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    action: Mapped[str] = mapped_column(String(120))
    risk_level: Mapped[str] = mapped_column(String(20), default="LOW")
    identity_assurance: Mapped[str] = mapped_column(String(30), default="ANONYMOUS")
    decision: Mapped[str] = mapped_column(String(40))
    reason_code: Mapped[str] = mapped_column(String(120), default="")
    rule_ids: Mapped[list] = mapped_column(JSON, default=list)
    policy_version: Mapped[int] = mapped_column(Integer, default=1)
    confidence_signals: Mapped[dict] = mapped_column(JSON, default=dict)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ToolExecution(Base, TimestampMixin):
    __tablename__ = "tool_executions"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    agent_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    tool_name: Mapped[str] = mapped_column(String(120))
    risk_level: Mapped[str] = mapped_column(String(20), default="LOW")
    args_redacted: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="PENDING")
    result_redacted: Mapped[dict] = mapped_column(JSON, default=dict)
    error_detail: Mapped[str] = mapped_column(Text, default="")
    idempotency_key: Mapped[str | None] = mapped_column(String(320), nullable=True)
    requested_by_type: Mapped[str] = mapped_column(String(30), default="AI")  # AI|MCP|HUMAN_API
    approved_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# ---------------------------------------------------------------- channels & integrations
class Channel(Base, TimestampMixin):
    __tablename__ = "channels"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # WEB|WHATSAPP|TELEGRAM|EMAIL|API|MESSENGER|INSTAGRAM|VOICE
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE")


class ChannelAccount(Base, TimestampMixin):
    __tablename__ = "channel_accounts"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    channel_id: Mapped[str] = mapped_column(ForeignKey("channels.id"), index=True)
    external_account_id: Mapped[str] = mapped_column(String(320), default="")
    display_name: Mapped[str] = mapped_column(String(200), default="")
    credentials_enc: Mapped[str] = mapped_column(Text, default="")
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="CONNECTED")
    last_error: Mapped[str] = mapped_column(Text, default="")


class WebhookEvent(Base, TimestampMixin):
    __tablename__ = "webhook_events"
    id = _id()
    organization_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    channel_account_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    provider_event_id: Mapped[str | None] = mapped_column(String(320), nullable=True)
    signature_valid: Mapped[bool] = mapped_column(Boolean, default=False)
    payload_hash: Mapped[str] = mapped_column(String(64), default="")
    raw_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    process_status: Mapped[str] = mapped_column(String(30), default="RECEIVED")
    error_detail: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (UniqueConstraint("channel_account_id", "provider_event_id"),)


class Delivery(Base, TimestampMixin):
    __tablename__ = "deliveries"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id"), index=True)
    channel_account_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    provider_message_id: Mapped[str | None] = mapped_column(String(320), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="QUEUED")
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str] = mapped_column(Text, default="")
    pricing_category: Mapped[str | None] = mapped_column(String(40), nullable=True)
    billable: Mapped[bool | None] = mapped_column(Boolean, nullable=True)


class Integration(Base, TimestampMixin):
    __tablename__ = "integrations"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))  # BOTPRESS|VOICEFLOW|CRM|ORDER_API|EMAIL_SMTP
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    credentials_enc: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="DISCONNECTED")
    capabilities_cache: Mapped[dict] = mapped_column(JSON, default=dict)


# ---------------------------------------------------------------- usage, audit, evaluation
class UsageEvent(Base):
    __tablename__ = "usage_events"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    provider: Mapped[str] = mapped_column(String(80), default="")
    model: Mapped[str] = mapped_column(String(160), default="")
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    units: Mapped[int] = mapped_column(Integer, default=1)
    cost_microusd_estimate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_source: Mapped[str] = mapped_column(String(30), default="UNKNOWN")
    conversation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id = _id()
    organization_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    actor_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    actor_type: Mapped[str] = mapped_column(String(30), default="USER")
    action: Mapped[str] = mapped_column(String(160))
    entity_type: Mapped[str] = mapped_column(String(80), default="")
    entity_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class EvaluationDataset(Base, TimestampMixin):
    __tablename__ = "evaluation_datasets"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    version: Mapped[str] = mapped_column(String(40), default="v1")
    description: Mapped[str] = mapped_column(Text, default="")


class EvaluationItem(Base, TimestampMixin):
    __tablename__ = "evaluation_items"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("evaluation_datasets.id"), index=True)
    question: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(20), default="en")
    category: Mapped[str] = mapped_column(String(40))
    expected_answer: Mapped[str] = mapped_column(Text, default="")
    expected_behavior: Mapped[str] = mapped_column(Text, default="")
    expected_citation_chunk_ids: Mapped[list] = mapped_column(JSON, default=list)
    expected_tool_calls: Mapped[list] = mapped_column(JSON, default=list)
    handover_required: Mapped[bool] = mapped_column(Boolean, default=False)
    refusal_required: Mapped[bool] = mapped_column(Boolean, default=False)
    risk_level: Mapped[str] = mapped_column(String(20), default="LOW")
    rubric: Mapped[dict] = mapped_column(JSON, default=dict)
    position: Mapped[int] = mapped_column(Integer, default=0)


class EvaluationRun(Base, TimestampMixin):
    __tablename__ = "evaluation_runs"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("evaluation_datasets.id"), index=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="QUEUED")
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    temporal_workflow_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EvaluationResult(Base, TimestampMixin):
    __tablename__ = "evaluation_results"
    id = _id()
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), index=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("evaluation_runs.id"), index=True)
    item_id: Mapped[str] = mapped_column(ForeignKey("evaluation_items.id"), index=True)
    retrieved_chunk_ids: Mapped[list] = mapped_column(JSON, default=list)
    answer: Mapped[str] = mapped_column(Text, default="")
    citations_valid: Mapped[bool] = mapped_column(Boolean, default=False)
    outcome: Mapped[str] = mapped_column(String(40), default="UNANSWERED")
    tool_trace: Mapped[dict] = mapped_column(JSON, default=dict)
    policy_trace: Mapped[dict] = mapped_column(JSON, default=dict)
    failure_reason: Mapped[str] = mapped_column(Text, default="")
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
