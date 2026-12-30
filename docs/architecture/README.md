# Architecture Documents — Index

Status: **D1–D7 owner-approved 2026-12-30 (ADRs 0001–0007); Trustworthy-AI requirements integrated; v1 implemented** — see repository README for the live demo, test evidence, and honest v1 simplifications. Remaining phase-gated items (live provider verification, voice, SSE streaming) are listed there.
Date: 2026-12-30 (v1.0) · Workspace state at inspection: empty directory, not a git repository, no existing code.
Primary success metric: **Trustworthy Resolution** — solve what the AI is authorized/capable of solving; safely refuse or hand over everything else, measurably (TECHNOLOGY_DECISIONS §10.6).

| # | Document | What it decides |
|---|----------|-----------------|
| 1 | [SYSTEM_ARCHITECTURE.md](./SYSTEM_ARCHITECTURE.md) | System shape: modular monolith + workers, component diagram, ownership matrix |
| 2 | [DATABASE_DESIGN.md](./DATABASE_DESIGN.md) | Postgres schema, multi-tenancy strategy, Qdrant layout, retention |
| 3 | [CONVERSATION_LIFECYCLE.md](./CONVERSATION_LIFECYCLE.md) | Conversation/message state machines, turn pipeline incl. policy gate, tone/language (en/bn), refusal behaviour, answered-vs-resolved |
| 4 | [RAG_ARCHITECTURE.md](./RAG_ARCHITECTURE.md) | Ingestion (Docling-only v1), chunking, hybrid retrieval, reranking, citations, conflict/staleness, multilingual embeddings |
| 5 | [CHANNEL_INTEGRATION_ARCHITECTURE.md](./CHANNEL_INTEGRATION_ARCHITECTURE.md) | Channel port, WhatsApp deep-dive (CSW/template guardrails), Botpress/Voiceflow adapters, capability matrix |
| 6 | [TOOL_AND_AUTOMATION_ARCHITECTURE.md](./TOOL_AND_AUTOMATION_ARCHITECTURE.md) | Tool registry, **Business Policy Engine**, risk levels, verified claims, refund state machine, Temporal, MCP |
| 7 | [HUMAN_HANDOFF_ARCHITECTURE.md](./HUMAN_HANDOFF_ARCHITECTURE.md) | Handoff triggers, handoff package (intent/attempts/evidence/unresolved), refusal-vs-handover, inbox, SLA |
| 8 | [SECURITY_ARCHITECTURE.md](./SECURITY_ARCHITECTURE.md) | AuthN/Z (email+JWT, `auth_assurance`), tenancy isolation, secrets, webhooks, prompt-injection defence, trust auditability |
| 9 | [EVALUATION_STRATEGY.md](./EVALUATION_STRATEGY.md) | **100-question benchmark (25/20/15/15/10/10/5)**, eight mandated metrics, outcome accounting, regression gates, analytics definitions |
| 10 | [TECHNOLOGY_DECISIONS.md](./TECHNOLOGY_DECISIONS.md) | Stack choices, **approved D1–D7**, pricing/licence findings, alternatives, ADR register, Trustworthy-AI decisions §10.6 |
| 11 | [IMPLEMENTATION_ROADMAP.md](./IMPLEMENTATION_ROADMAP.md) | Phased sequence, estimates, risks, acceptance criteria mapping |

## Research basis (official docs, accessed 2026-12-30)

- WhatsApp Business Platform: webhook endpoint creation/verification, pricing, customer-service window, templates — developers.facebook.com/documentation/business-messaging/whatsapp/…
- Botpress: Chat API & Runtime API docs, authentication (PATs, integration access keys), pricing page + May 2026 pricing update — botpress.com/docs, botpress.com/pricing
- Voiceflow: Knowledge Base API, Conversations/General Runtime API, credits pricing table, billing overview — voiceflow.com/docs
- PydanticAI: Agents, Tools/Toolsets, structured output — pydantic.dev/docs/ai
- Qdrant: hybrid queries, RRF, search tuning — qdrant.tech/documentation
- Temporal: Python SDK (1.38.x), message passing (Signals/Queries/Updates), Cloud pricing/limits — docs.temporal.io
- MCP: specification 2026-07-28, Tools, Authorization (OAuth 2.1 resource server) — modelcontextprotocol.io; Python SDK v2 — py.sdk.modelcontextprotocol.io
- FastAPI/Pydantic v2: FastAPI ≥0.128 requires Pydantic v2 — fastapi.tiangolo.com
- Docling: supported formats, DocumentConverter — docling-project.github.io; PyMuPDF licensing — pymupdf.io (AGPL/commercial)
- Arize Phoenix: OTLP tracing, evaluators incl. PII detection — arize.com/docs/phoenix

> Pricing and plan limits in these docs are snapshots from the access date above and **must be
> re-verified against the vendor page at implementation time** (see TECHNOLOGY_DECISIONS.md §10.2).

## Decision records

Owner-approved decisions D1–D7 are recorded as ADRs in [`../adr/`](../adr/README.md)
(0001 Temporal hosting · 0002 Docling-only · 0003 Botpress spike · 0004 providers by
measurement · 0005 email+JWT auth · 0006 Messenger/IG deferred · 0007 Phoenix self-hosted).

## Approval gate

D1–D7 are approved. The revised set (incl. Trustworthy-AI requirements) now awaits **final
architecture review**; Phase 2 implementation starts only after that review completes.
No application code exists yet and none will be written before then.
