# Enterprise AI Customer Support & Automation Platform

A full-stack, multi-tenant **Enterprise AI Customer Support Platform** engineered for
evidence-backed answers (`Dense` + `Sparse` hybrid retrieval with `RRF` fusion), a server-side
**Business Policy Engine**, verifiable tool execution, human handover, and Model Context
Protocol (**MCP**) integration — running **100% locally out of the box with zero external API
keys required** (hosted LLM/embeddings are optional). Primary success metric:
**Trustworthy Resolution** — solve what the AI is authorized and capable of solving; safely
refuse or hand over everything else, measurably.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.170.4-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-15-black?logo=next.js&logoColor=white)
![React](https://img.shields.io/badge/React-19-20232A?logo=react&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-v1.14-E94B95?logo=qdrant&logoColor=white)
![Temporal](https://img.shields.io/badge/Temporal_SDK-1.38-blue?logo=temporal&logoColor=white)
![Status](https://img.shields.io/badge/Status-Release_Candidate-yellowgreen)

[Documentation](docs/README.md) · [Architecture & Diagrams](docs/diagrams/README.md) · [API Reference](docs/api/README.md) · [Benchmark Report](docs/evaluation/failure-analysis.md) · [Project Audit](docs/audit/PROJECT_AUDIT.md) · [Security Model](docs/security/THREAT_MODEL.md)

> **Release status:** release branch pushed after independent audit — see [`PROJECT_STATUS.md`](PROJECT_STATUS.md)
> for the verified feature inventory, audit findings, and readiness classification.
> No `LICENSE` file yet (owner selection pending — see §23).

---

## Problem Statement

Organizations store critical support knowledge across fragmented help centers, PDFs, product
docs, policies, order systems, and runbooks. Standard keyword search misses intent, while
naive LLM chatbots suffer from:

- Unverified or hallucinated answers when reliable knowledge is missing — with no traceable citations.
- Unauthorized refund, discount, compensation, or timeline promises the AI was never approved to make.
- Broken tenant boundaries where one customer's documents or orders leak into another's answers.
- Silent confidence when sources conflict or are outdated, instead of refusing or escalating.
- Vanity metrics ("answered") instead of verified resolutions — and tight lock-in to a single chatbot vendor, vector database, or paid cloud API.

This platform is designed against those failure modes: grounded answers with citations or an
explicit "I don't have reliable information", financial commitments only from verified states,
tenant isolation enforced in code *and* vector filters, and evaluation with a fixed
100-question benchmark whose wrong-answer rate is honestly reported.

## 1. Project Overview

A multi-tenant customer-support automation platform built around a **Business Policy Engine**:
every consequential AI action or statement passes intent detection, identity verification,
policy and permission checks, approval requirements, tool execution, and *verified-result*
confirmation before anything reaches the customer. The AI may propose; server-side policy
disposes. Refusals and correct handovers are first-class successful outcomes.

## 2. How It Differs

- **Policy before generation** — intent → identity assurance → policy → permission → approval →
  tool → **verified result** → response. The LLM cannot bypass any step.
- **Refusal is a correct outcome** — no reliable evidence, conflicting sources, or an
  unauthorized commitment means a polite refusal + specialist handover, never improvisation.
- **Measured, not marketed** — a frozen 100-question benchmark (25/20/15/15/10/10/5, 20 Bangla)
  with single-label outcomes; dev baseline **65% correct · 24% wrong · 0 unsafe commitments**
  (synthetic fixture, local engine — see [Benchmark Report](docs/evaluation/failure-analysis.md)).
- **Provider-independent** — engine port (Native · Botpress · Voiceflow), embedding profiles,
  and channel adapters; Qdrant/Postgres are rebuildable derived state, Postgres is truth.

## Screenshots

Genuine captures from a local Docker run with a freshly registered workspace (no customer data):

| Login | Overview (measured analytics) |
|---|---|
| ![Login](assets/screenshots/01-login.png) | ![Dashboard](assets/screenshots/02-dashboard.png) |

| Inbox | Evaluation lab |
|---|---|
| ![Inbox](assets/screenshots/03-inbox.png) | ![Evaluation](assets/screenshots/04-evaluation.png) |

Knowledge management: ![Knowledge](assets/screenshots/05-knowledge.png)

## 3. Product Features

- **Multi-tenant SaaS core**: organizations, workspaces, memberships/roles
  (OWNER/ADMIN/SUPPORT_MANAGER/SUPPORT_AGENT/VIEWER), audit events.
- **Custom RAG engine** (§5) with hybrid dense+sparse retrieval, RRF fusion, reranker port,
  structure-aware parent-child chunking, citations as database rows, conflict/staleness flags.
- **Agent builder**: immutable versioned configs (engine, tone incl. brand, languages en/bn,
  knowledge bases, tool allowlist, retrieval/handoff/refusal policy), publish flips a pointer.
- **Business Policy Engine** (§7): risk levels LOW/MEDIUM/HIGH, identity assurance levels,
  typed decisions (`ALLOW`, `REQUIRE_CUSTOMER_CONFIRMATION`, `REQUIRE_HUMAN_APPROVAL`,
  `DENY_REFUSE`, `ESCALATE_HANDOVER`) written to append-only `policy_evaluations`.
- **Tickets & refund cases**: SLA fields, history, internal notes; refund state machine
  REQUESTED → ELIGIBILITY_CHECKING → ELIGIBLE/NOT_ELIGIBLE → PENDING_APPROVAL →
  APPROVED/REJECTED → PROCESSING → COMPLETED/FAILED.
- **Human handover** (§8): 11 triggers, full handoff package, AI silence under human control.
- **Channels**: website widget (token-scoped), WhatsApp Business Cloud API (direct to Meta),
  Telegram/API planned via the same port, email planned; Messenger/Instagram deferred (ADR-0006).
- **Engine adapters**: Native (PydanticAI-capable; local extractive engine by default),
  Botpress Chat API, Voiceflow Conversations/KB APIs — behind one port, capability-gated.
- **MCP server**: Streamable HTTP, JWT resource-server auth, org from token claims,
  org-scoped audited tools.
- **Evaluation lab**: versioned 100-question benchmark, 8 mandated metrics, regression gates.
- **Analytics**: answered-by-AI ≠ correctly-resolved are different, labelled numbers.

## 4. System Architecture

Modular monolith (FastAPI) + worker entrypoints from the same codebase; Next.js admin app;
PostgreSQL is the sole source of truth, Qdrant is a rebuildable derived index, Redis is
ephemeral (rate-limit/cache), Temporal holds execution state for durable waits, objects are
stored in a local directory (S3-style keys) in v1. Diagrams: [`docs/diagrams/`](docs/diagrams/README.md).
Design history: [`docs/architecture/`](docs/architecture/README.md), ADRs in [`docs/adr/`](docs/adr/README.md).

## 5. Complete RAG Pipeline

`source (file/URL/text/API) → extraction (Docling worker / lightweight parsers, provenance recorded)
→ normalisation (structured sections in Postgres + S3-key originals) → structure-aware chunking
(leaves ~260 tokens + parent sections, table-aware) → embedding profiles (dimension-locked;
hash dev default, FastEmbed/hosted optional) → Qdrant indexing (named dense+sparse vectors,
org/KB payload filters)`. Query path: rewrite/multi-query (budgeted) → hybrid prefetch
(dense+sparse, *server-built* tenant filter) → Reciprocal Rank Fusion → optional reranker →
context assembly (parent expansion, token budget, citation stubs, untrusted-data framing) →
generation (extractive local engine or PydanticAI when configured) → deterministic citation +
claim-provenance + commitment validation → answer, clarify, refuse, or hand over.
Conflicting/stale sources are flagged and surfaced, never silently resolved.

## 6. Customer Support Workflow

Every channel normalises to one `InboundEvent`. The turn pipeline is:
ingest (idempotent) → resolve customer/conversation → control guard (HUMAN ⇒ persist-only)
→ classify intent/language → retrieve → compose draft → **policy engine** → permitted tools
(audited, timeout, verified results) → validate citations/claims/commitments → deliver via
channel adapter → learn (summary, usage, analytics). Resolution is reclassified as
`CORRECTLY_RESOLVED` only on a verified outcome (tool-confirmed, customer/agent-confirmed,
or no-reopen window), never on send.

## 7. Refund and Policy Engine

The AI must never independently promise refund approval or amounts, payment reversals,
compensation, discounts, free products, account credits, or settlements. A customer asking
for a refund creates a `REQUESTED` case and a pending human approval; **requested ≠ eligible
≠ approved ≠ processed ≠ completed**, and each transition requires a verified tool result or
a recorded human decision (SUPPORT_MANAGER+). WhatsApp templates obey the same rule: variables
are filled only from verified states.

## 8. Human Handover Architecture

Triggers (§HANDOFF doc): explicit human request; HIGH-risk approval; low confidence /
no reliable information; repeated failure or dissatisfaction; tool failure or inconsistent
data; outside authorized capability or unverifiable identity; conflicting/outdated sources;
sensitive topics; org rules; SLA breach. Takeover stops autonomous AI replies (checked at
turn start *and* re-checked before send); the agent receives intent, attempted solutions,
retrieved evidence, tool/policy traces, unresolved issues, category/priority, and a draft
suggested reply (never auto-sent). Agents may explicitly resume AI.

## 9. Multi-tenant Security

Org id always derives from verified token claims, never request bodies. Every query is
org-scoped in service code; Qdrant filters are built server-side; cross-org ids return
404 (no existence oracle); customer-bound tools force the bound customer. Passwords are
Argon2id; access JWTs are short-lived (15 min) with rotating, reuse-detecting refresh
tokens; channel/integration secrets are envelope-encrypted at rest; webhook signatures are
verified over raw bodies and failures are loud. See [`SECURITY.md`](SECURITY.md) and
[`docs/security/audit-2026-12-30.md`](docs/security/audit-2026-12-30.md) for the independent
audit, including the critical findings fixed during release preparation.

## 10. MCP Integration

Official Python MCP SDK (pinned `<2`; v2 renamed FastMCP→MCPServer). Streamable HTTP at
`/mcp`; we are an OAuth-2.1-style **resource server**: callers present platform JWTs,
organization comes from claims via a per-request context variable, `tools/list` varies by
caller context, and writes (`create_support_ticket`, `escalate_conversation`) are audited
`tool_executions`. HIGH-risk actions through MCP still hit the policy approval gate.
`get_order_status` returns *unavailable* when no order integration is configured — statuses
are never fabricated.

## 11. WhatsApp and Other Integrations

WhatsApp uses the **official Meta Cloud API directly** (no BSP): GET hub verification,
`X-Hub-Signature-256` HMAC over the raw body (fail-closed when no app secret is configured),
`wamid` idempotency, 24-hour customer-service-window enforcement with pre-approved-template
fallback only when mapped, status/pricing webhooks recorded verbatim. **Not live-verified**
— requires a real Meta app/test number. Botpress (Chat API proxy spike, mock-tested) and
Voiceflow (Conversations + KB query APIs, mock-tested) sit behind the engine port; live
verification needs customer-managed provider accounts. Voice is designed (provider-led via
Voiceflow Voice) but **not connected**.

## 12. Technology Stack

Next.js 15 / React 19 / TypeScript · FastAPI (Pydantic v2) / SQLAlchemy 2 async / Alembic ·
PostgreSQL 17 · Qdrant 1.14 · Redis 7 · Temporal (Python SDK 1.38; self-hosted dev,
Cloud-compatible prod) · Arize Phoenix (self-hosted, OTLP) · MCP Python SDK 1.x (pinned) ·
PydanticAI (optional extra) · Docling (optional worker extra) / pypdf · FastEmbed (optional) ·
Docker Compose · uv · GitHub Actions (CI in `.github/workflows/ci.yml`).
Full dependency/licence inventory: [`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md).

## 13. Database Architecture

PostgreSQL holds all business truth (see [`docs/architecture/DATABASE_DESIGN.md`](docs/architecture/DATABASE_DESIGN.md)
and the [ERD diagram](docs/diagrams/12-database-erd.md)): organizations/workspaces/users/
memberships/refresh_tokens; customers/channel_identities; conversations/messages/citations/
summaries; tickets/events/notes; refund_cases; knowledge_bases/sources/documents/chunks/jobs;
agents/versions; policies/policy_evaluations; tool_executions; channels/accounts/
webhook_events/deliveries; integrations; usage_events; audit_events; evaluation
datasets/items/runs/results. Qdrant points reference chunk ids; chunk text lives in Postgres.

## 14. API Documentation

FastAPI publishes OpenAPI at **`GET /docs`** (Swagger UI) and `/openapi.json` when the API
runs. Key surfaces: `/auth/*`, `/org/*`, `/agents/*`, `/knowledge/*` (incl. `/playground`),
`/conversations/*`, `/widget/*`, `/tickets/*`, `/refund-cases/*`, `/tools/*`,
`/channels/*`, `/webhooks/whatsapp`, `/analytics/summary`, `/evaluation/*`, `/audit`, `/health`.

## 15. Installation Guide

Prerequisites: Docker + Compose (recommended) **or** Python ≥3.12 with `uv`, Node ≥22.
Local (no Docker): `cd apps/api && uv sync --group dev && uv run uvicorn app.main:app --port 8000`
(SQLite default), then `cd ../web && npm install && npm run dev`. Set `JWT_SECRET` to a long
random value even locally; production mode (`ENVIRONMENT=production`) refuses to boot without
a ≥32-char secret and an encryption key.

## 16. Docker Setup

```bash
cp .env.example .env   # set JWT_SECRET and SECRETS_ENCRYPTION_KEY (compose fails fast otherwise)
docker compose up -d   # api, web, postgres, redis, qdrant, temporal, worker, mcp-server
docker compose --profile observability up -d phoenix
```
Host ports are remapped (Postgres 15432, Qdrant 16333, Redis 16379) to avoid clashes with
common local services. Dev database credentials in compose (`support`/`support`) are
**local-only** — override in any shared environment.

## 17. Environment Variables

See [`.env.example`](.env.example) — core (`ENVIRONMENT`, `AUTO_CREATE_TABLES`),
auth (`JWT_SECRET`, `JWT_ACCESS_TTL_MINUTES`, `JWT_REFRESH_TTL_DAYS`, `SECRETS_ENCRYPTION_KEY`),
infra (`DATABASE_URL`, `REDIS_URL`, `QDRANT_URL`, `S3_*`, `TEMPORAL_TARGET/NAMESPACE`,
`PHOENIX_ENDPOINT`), AI (`LLM_PROVIDER/API_KEY/MODEL`, `EMBEDDING_PROVIDER/DIM/MODEL`),
WhatsApp (`WHATSAPP_VERIFY_TOKEN/APP_SECRET` fallbacks), `MCP_PORT`, `CORS_ORIGINS`,
`RATE_LIMIT_DISABLED` (tests only).

## 18. Evaluation and Benchmark Results

Exactly-100 benchmark (25 FAQ · 20 product · 15 order · 15 policy · 10 ambiguous ·
10 handover · 5 refusal; 20 Bangla) in `datasets/evaluation/`, executed by the lab against
the fixture corpus. **Latest executed run (local deterministic engine + hash/TF-IDF dev
embeddings): 65 correct · 24 wrong · 8 correct handovers · 3 appropriate refusals ·
0 unsafe commitments · citation validity 100% · tool correctness 75%** — wrong-answer rate
24% by the mandated definition. This is a development baseline, **not** a production
accuracy claim. Failure analysis: [`docs/evaluation/failure-analysis.md`](docs/evaluation/failure-analysis.md).

## 19. Known Limitations

- **Extractive local engine** by default (hosted LLM via PydanticAI is config-gated fallback).
- **Development hash+TF-IDF embeddings** (lexical); semantic quality needs FastEmbed/hosted.
- **Optional hosted embedding providers** are implemented but not live-verified.
- **Local directory-based object storage** with S3-style keys (MinIO's Docker Hub image was
  withdrawn upstream; S3 endpoint is deployment config).
- **Optional Docling**: not in the default API image; PDF falls back to `pypdf` with provenance.
- **Thin Temporal workflows**: ingestion bookkeeping + approval-wait; API runs ingestion inline
  as fallback when Temporal is unreachable.
- **REST polling instead of implemented SSE** in the demo UI (streaming designed, not wired).
- **Mock-tested external integrations**: WhatsApp/Botpress/Voiceflow/hosted-LLM are not live-verified.
- **Voice integration not connected** (designed, provider-led).
- **Alembic migration limitations**: environment included; dev uses `AUTO_CREATE_TABLES=true` —
  generate the initial revision before production deploys.
- Rate limiting is in-memory per process (move to Redis/edge in production); Phoenix receives
  no spans until OTLP instrumentation is enabled in code; VIEWER role currently sees full
  conversation PII (masking planned); multi-org membership switching uses the first membership.

## 20. Security

Please read [`SECURITY.md`](SECURITY.md) for reporting and the supported-scope statement.
The independent audit (findings F-01…F-10 fixed, residual findings with severities) is in
[`docs/security/audit-2026-12-30.md`](docs/security/audit-2026-12-30.md). Never commit a filled
`.env`; compose requires `JWT_SECRET` from the environment.

## 21. Roadmap

See [`ROADMAP.md`](ROADMAP.md): live-provider verification spikes (WhatsApp/Botpress/Voiceflow),
hosted LLM + semantic embeddings selected by benchmark, SSE streaming, Temporal deepening
(SLA/entity workflows), voice via provider, Messenger/Instagram eligibility spike, Redis-backed
rate limiting, PII masking for VIEWER, full Alembic baseline, Phoenix instrumentation.

## 22. Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). In short: `uv sync --group dev`, `pytest` must pass,
frontend must build, benchmark safety gate (`UNSAFE_COMMITMENT = 0`) must hold, and no
secrets/customer data in commits.

## 23. Licensing

**Pending owner selection — no `LICENSE` file has been added yet.** Do not redistribute
until the owner chooses a licence. Third-party dependencies retain their own licences
(inventoried in [`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md)); note in
particular that PyMuPDF (AGPL/commercial) is deliberately **not** a dependency (ADR-0002).

## 24. Author and Acknowledgements

Built as an enterprise AI support platform prototype with an audit-first release process.
Acknowledgements: Meta (WhatsApp Business Platform docs), Botpress, Voiceflow, Temporal,
Qdrant, Arize Phoenix, Model Context Protocol, PydanticAI/FastAPI, Docling (LF AI & Data),
and the open-source dependencies inventoried in `docs/THIRD_PARTY_NOTICES.md`.
Individual authorship/copyright will be recorded by the owner at licence selection.
