# Enterprise AI Customer Support & Automation Platform

A full-stack, multi-tenant **Enterprise AI Customer Support Platform** engineered for
evidence-backed answers (`Dense` + `Sparse` hybrid retrieval with `RRF` fusion), a server-side
**Business Policy Engine**, verifiable tool execution, human handover, and Model Context
Protocol (**MCP**) integration — running **100% locally out of the box with zero external API
keys required** (hosted LLM and embedding providers are optional).

**Primary success metric: Trustworthy Resolution** — resolve what the AI is authorized and
capable of resolving; safely refuse or hand over everything else, measurably.

[![CI](https://github.com/sudoguy47/Support-chatbots/actions/workflows/ci.yml/badge.svg?branch=release%2Faudit-prep)](https://github.com/sudoguy47/Support-chatbots/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.170.4-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-15.3-black?logo=next.js&logoColor=white)
![React](https://img.shields.io/badge/React-19.1-20232A?logo=react&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-5.8-3178C6?logo=typescript&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-v1.14-E94B95?logo=qdrant&logoColor=white)
![Temporal](https://img.shields.io/badge/Temporal_SDK-1.38-blue?logo=temporal&logoColor=white)
![MCP](https://img.shields.io/badge/MCP_SDK-1.x-6E56CF)
![Status](https://img.shields.io/badge/Status-Release_Candidate-yellowgreen)

[Documentation](docs/README.md) · [Architecture & Diagrams](docs/diagrams/README.md) · [Interactive Motion Pipeline](docs/architecture/motion-pipeline.html) · [API Reference](docs/api/README.md) · [Benchmark Report](docs/evaluation/failure-analysis.md) · [Project Audit](docs/audit/PROJECT_AUDIT.md) · [Security Model](docs/security/THREAT_MODEL.md)

> **Release & License Status:** Published on branch `release/audit-prep` after an independent
> audit (critical/high findings `F-01`–`F-10` fixed with regression tests; residual risks
> disclosed in [`docs/security/audit-2026-12-30.md`](docs/security/audit-2026-12-30.md)).
> **No `LICENSE` file has been added yet** — pending owner selection (see [§20](#20-license)).
> Live external integrations (WhatsApp, Botpress, Voiceflow, hosted LLMs) are implemented and
> mock/locally tested, **not live-verified** against provider accounts.

<details>
<summary><strong>Table of Contents</strong></summary>

1. [Overview & Problem Statement](#1-overview--problem-statement)
2. [Goals, Intended Users & Design Principles](#2-goals-intended-users--design-principles)
3. [Key Features & Implementation Status](#3-key-features--implementation-status)
4. [Application Screenshots](#4-application-screenshots)
5. [System Architecture & Motion Graphics Pipeline](#5-system-architecture--motion-graphics-pipeline)
6. [Technology Stack](#6-technology-stack)
7. [Core Workflows](#7-core-workflows)
8. [Project Structure](#8-project-structure)
9. [Getting Started](#9-getting-started)
10. [Environment Configuration](#10-environment-configuration)
11. [Database Setup & Schema Overview](#11-database-setup--schema-overview)
12. [API Documentation](#12-api-documentation)
13. [Testing & Quality Assurance](#13-testing--quality-assurance)
14. [Deployment](#14-deployment)
15. [Security & Multi-Tenant Isolation](#15-security--multi-tenant-isolation)
16. [Performance & Benchmark Evaluation](#16-performance--benchmark-evaluation)
17. [Known Limitations](#17-known-limitations)
18. [Roadmap](#18-roadmap)
19. [Contributing](#19-contributing)
20. [License](#20-license)
21. [Acknowledgements & Maintainer](#21-acknowledgements--maintainer)

</details>

---

## 1. Overview & Problem Statement

Organizations store support knowledge across fragmented help centers, PDFs, DOCX manuals,
product docs, policies, order systems, and runbooks. Keyword search misses intent, while
naive LLM chatbots introduce severe operational risk. This platform replaces unconstrained
generation with a **server-side Business Policy Engine**: every consequential action passes
intent classification, identity assurance, policy checks, agent tool-allowlist gating,
approval requirements, and verified-result persistence before reaching the customer.

| Enterprise Chatbot Failure Mode | Platform Defense (Implemented in Code) |
|---|---|
| **Hallucinated answers** when evidence is missing | Hybrid RAG gated by `MIN_CONTEXT_SCORE = 0.20`; insufficient context triggers `DENY_REFUSE` + specialist ticket instead of guessing |
| **Unauthorized financial promises** (refunds, credits, discounts) | Server-side `HIGH`-risk policy floor + `COMMITMENT_PATTERNS` guardrail; `RefundCase` starts at `REQUESTED` and requires `SUPPORT_MANAGER+` approval |
| **Cross-tenant data leakage** | `organization_id` derived strictly from verified JWT claims (`Principal`), enforced in ORM queries and server-built Qdrant payload filters; cross-org IDs return `404` |
| **Silent answers on conflicting/stale docs** | `conflict` and `stale_only` flags route to `ESCALATE_HANDOVER` instead of silently choosing one document |
| **Vanity resolution metrics** ("answered") | Separate tracked states: `ANSWERED` ≠ `CORRECTLY_RESOLVED` (verified outcome required); frozen 100-question benchmark reports exact wrong-answer rate |
| **Single-vendor lock-in** | `AgentEnginePort` (Native · Botpress · Voiceflow), pluggable embedding profiles, channel adapters, and PostgreSQL as canonical truth over rebuildable Qdrant indices |

---

## 2. Goals, Intended Users & Design Principles

### Intended Users

- **Support Operations & Managers (`OWNER`, `ADMIN`, `SUPPORT_MANAGER`)**: Configure versioned agents, curate knowledge bases, review `HIGH`-risk refund/tool approvals, monitor measured analytics, and run regression benchmarks.
- **Support Agents (`SUPPORT_AGENT`)**: Handle escalated conversations in the unified Inbox with full handoff context packages, take over/resume AI control safely, and manage tickets.
- **Platform & AI Engineers**: Integrate external tools over authenticated MCP (`/mcp`), evaluate retrieval/prompt changes against the frozen 100-Q benchmark, and plug in optional hosted LLMs, embeddings, or channel providers.
- **Auditors & Read-Only Stakeholders (`VIEWER`)**: Inspect operational dashboards (see [Known Limitations](#17-known-limitations) regarding pending PII masking for `VIEWER`).

### Core Design Principles

1. **Policy before generation** — `intent → identity assurance → policy → permission → approval → tool → verified result → response`. The LLM proposes; server-side code disposes.
2. **Refusal is a first-class outcome** — Politely refusing or escalating an ungrounded or unauthorized request counts as trustworthy behavior, never improvisation.
3. **Measured, not marketed** — Development benchmark numbers are reported honestly alongside failure breakdowns (`65%` correct · `24%` wrong · `0` unsafe commitments on the local dev engine).
4. **PostgreSQL as sole source of truth** — Chunk text, citations, policy evaluations, tool executions, refund states, and tickets live in PostgreSQL; Qdrant is a derived, rebuildable index.
5. **Local-first reproducibility** — Full Docker Compose topology boots locally with zero paid API keys; optional hosted providers sit behind narrow ports.

---

## 3. Key Features & Implementation Status

Status classifications mirror [`PROJECT_STATUS.md`](PROJECT_STATUS.md) honestly — installed dependencies and mocked tests are never presented as live-verified integrations.

| Feature / Subsystem | Status | Notes & Evidence |
|---|---|---|
| Multi-tenant FastAPI backend (`apps/api`, 56 routes) | **Verified** | Modular monolith; `18 passed, 3 xfailed` pytest suite; `/health` 200 in Docker |
| Next.js 15 admin & agent UI (`apps/web`, 15 routes) | **Verified (build)** | Overview, Inbox, Tickets, AI Agents, Knowledge, Channels, Integrations, Evaluation, Audit Logs, Settings |
| PostgreSQL 17 + SQLAlchemy 2 async (36 tables) | **Verified** | Org-scoped schema auto-created in dev; Alembic env present (baseline revision pending) |
| Qdrant v1.14 hybrid `dense` + `sparse` RRF (`k=60`) | **Verified locally** | Collection `chunks_v1` with mandatory server-built tenant payload filters |
| PostgreSQL cosine + TF-IDF fallback retriever | **Verified** | Keeps dev/tests runnable without Qdrant; fallback announced in trace metadata |
| Business Policy Engine & append-only audit log | **Verified (core)** | Risk levels `LOW`/`MEDIUM`/`HIGH`, allowlist gating (Audit `F-09`), `policy_evaluations` |
| Agent Builder (immutable versions, one-time widget key) | **Verified** | Configs versioned; publishing flips pointer and returns one-time widget key |
| Human Handover & Mid-Turn Race Recheck | **Verified (core)** | 11 triggers, handoff package, AI silence under `HUMAN` control, DB recheck (Audit `F-10`) |
| Evaluation Lab (frozen 100-question benchmark) | **Verified** | Re-run baseline: `65%` correct, `24%` wrong, `8` handovers, `3` refusals, `0` unsafe |
| Tickets & Refund Approval State Machine | **Partially tested** | Forward-only `REFUND_TRANSITIONS` (`SUPPORT_MANAGER+`); SLA timers are fields only |
| MCP Server (Streamable HTTP at `/mcp`) | **Partially tested** | Official MCP SDK `<2`, Bearer JWT middleware + `ContextVar` org scope (Audit `F-02`/`F-03`) |
| Temporal Worker (self-hosted dev) | **Partially tested** | Polls task queue & executes locally; workflows are thin (API runs inline fallback) |
| WhatsApp Business Cloud API (direct to Meta) | **Mock / locally verified** | Raw-body `X-Hub-Signature-256` HMAC fail-closed (Audit `F-05`), `wamid` dedup, 24h CSW; **not live-verified** |
| Botpress (Chat API) & Voiceflow Engine Adapters | **Mock-tested** | Behind `AgentEnginePort`; **not live-verified** against provider accounts |
| Hosted LLM (`PydanticAI`), FastEmbed & `Docling` | **Configured** | Optional extras behind ports; local deterministic/hash/`pypdf` fallbacks are tested defaults |
| Redis 7 & Arize Phoenix (`observability` profile) | **Configured** | Containers healthy in compose; Redis rate limiter & Phoenix OTLP span wiring pending |
| Voice AI, Messenger/Instagram, SSE Streaming, SSO | **Planned** | Designed in ADRs / roadmap; not implemented in v1 |

---

## 4. Application Screenshots

Genuine captures from a local Docker Compose run against a freshly registered workspace (synthetic/empty state, zero customer data):

| Login & Workspace Registration | Overview (Measured Analytics) |
|---|---|
| ![Login screen](assets/screenshots/01-login.png) | ![Overview dashboard](assets/screenshots/02-dashboard.png) |

| Unified Agent Inbox | Evaluation Lab (100-Q Benchmark) |
|---|---|
| ![Agent Inbox](assets/screenshots/03-inbox.png) | ![Evaluation Lab](assets/screenshots/04-evaluation.png) |

| Knowledge Base Management |
|---|
| ![Knowledge Base Management](assets/screenshots/05-knowledge.png) |

---

## 5. System Architecture & Motion Graphics Pipeline

The platform is built as a **modular monolith** (`apps/api`) sharing one codebase across three runtime entrypoints — the HTTP API (`app.main`), the Temporal worker (`app.worker`), and the MCP resource server (`app.mcp_server`) — paired with a Next.js 15 web console (`apps/web`). **PostgreSQL 17** holds all canonical business state; **Qdrant v1.14** stores derived hybrid vectors; **Redis 7** is reserved for ephemeral rate-limiting/caching; **Temporal** handles durable waits/orchestration; and a local directory stores uploaded files with S3-style keys in v1.

```mermaid
flowchart TB
    subgraph clients["Clients"]
        WEBAPP["Admin / Agent UI<br/>Next.js :3000"]
        WIDGET["Website Widget<br/>widget JWT (ANONYMOUS)"]
        WAUSER["WhatsApp Users<br/>Meta Cloud API"]
        MCPCLIENT["External MCP Clients<br/>Bearer Platform JWT"]
    end

    subgraph api["apps/api — FastAPI Modular Monolith (:8000)"]
        AUTH["Auth · Orgs · RBAC<br/>core/deps.py Principal"]
        CONV["Conversations & Widget<br/>services/chat.py"]
        POLICY["Business Policy Engine<br/>domain/policy.py"]
        RAG["Hybrid RAG Pipeline<br/>ingestion + retrieval"]
        ENGINES["AgentEnginePort<br/>Native · Botpress · Voiceflow"]
        TOOLS["Tool Registry & Approvals<br/>routes/tools.py"]
        CHAN["Channels<br/>WhatsApp HMAC Adapter"]
        EVAL["Evaluation Lab<br/>100-Q Benchmark"]
        ANL["Analytics<br/>(measured only)"]
    end

    subgraph data["State Stores"]
        PG[("PostgreSQL 17<br/>Source of Truth (36 tables)")]
        QD[("Qdrant v1.14<br/>chunks_v1 (derived)")]
        REDIS[("Redis 7<br/>ephemeral")]
        OBJ[("Object Store<br/>local dir, S3-style keys")]
    end

    subgraph workers["Async & Protocol Workers"]
        TEMP["Temporal Worker<br/>app/worker.py"]
        MCP["MCP Server :8001<br/>app/mcp_server.py"]
        PHX["Arize Phoenix :6006<br/>(observability profile)"]
    end

    WEBAPP -->|HTTPS + JWT| AUTH
    WEBAPP --> CONV & TOOLS & EVAL & ANL & RAG
    WIDGET -->|widget JWT| CONV
    WAUSER -->|Webhooks + Graph API| CHAN
    CONV --> POLICY --> ENGINES
    ENGINES --> RAG
    ENGINES --> TOOLS
    RAG --> QD
    RAG --> OBJ
    AUTH & CONV & POLICY & TOOLS & EVAL & ANL --> PG
    MCPCLIENT -->|Streamable HTTP + JWT| MCP
    MCP --> PG
    TEMP -.->|thin activities today| PG
    api -.->|OTLP planned| PHX
    ENGINES -.->|optional hosted LLM| LLMP["Hosted LLM / Embeddings"]
    ENGINES -.->|mock-tested adapters| PROV["Botpress / Voiceflow"]
```

### Motion Graphics Pipeline — End-to-End Execution & Hybrid RAG

The animated motion graphics below trace the exact runtime execution paths in `apps/api/app/` (solid self-contained SVG animations with `@media (prefers-reduced-motion: reduce)` support — no external scripts or CDN fetches).

#### Pipeline 1: Policy-Gated Conversation Turn & Verifiable Tool Execution

![Policy-Gated Conversation Turn and Verifiable Tool Execution Pipeline](assets/animations/turn-execution-pipeline.svg)

*Walkthrough:* Every inbound turn resolves a verified `Principal` (Stage `01`), classifies language/intent and runs tenant-filtered hybrid RAG with the `MIN_CONTEXT_SCORE = 0.20` gate (Stage `02`), and enters the server-side `policy.evaluate()` gate (Stage `03`). Four deterministic lanes (Stage `04A`–`04D`) enforce draft citation/commitment checks + mid-turn `HUMAN` recheck (`ALLOW`), tool allowlist + `RefundCase(REQUESTED)` pause (`REQUIRE_HUMAN_APPROVAL`), specialist handoff (`ESCALATE_HANDOVER`), or polite refusal + `P3` ticket (`DENY_REFUSE`) before persisting verified state to PostgreSQL 17 (Stage `05`).

#### Pipeline 2: Knowledge Ingestion & Hybrid RRF Retrieval

![Document Ingestion and Hybrid RRF Retrieval Pipeline](assets/animations/rag-ingestion-retrieval-pipeline.svg)

*Walkthrough:* The **Write Lane** validates extensions and executable magic bytes, enforces per-hop SSRF checks on URLs, stores originals with `SHA-256` keys, extracts sections via optional `Docling` or `pypdf`/`DOCX-XML` fallbacks, chunks leaves (`~260` tokens) with parent links, and writes canonical text to PostgreSQL plus `dense`+`sparse` vectors to Qdrant `chunks_v1`. The **Read Lane** applies a mandatory server-built tenant filter, executes `FusionQuery(RRF, k=60)` (falling back loudly to PostgreSQL cosine + TF-IDF if unreachable), hydrates text from PostgreSQL, enforces `score ≥ 0.20` + conflict detection, and emits traceable `MessageCitation` rows.

> **Interactive Step-by-Step Explainer:** Open [`docs/architecture/motion-pipeline.html`](docs/architecture/motion-pipeline.html) locally in any browser (works completely offline) for interactive **Play / Pause**, **Prev / Next Step**, playback speed control, keyboard shortcuts (`Space`, `←`/`→`, `1`–`4`), clickable stage nodes, and live source-code + database-payload inspection across 4 execution scenarios.
>
> **All Editable Diagrams:** Browse the 14 editable Mermaid architecture diagrams in [`docs/diagrams/README.md`](docs/diagrams/README.md), design docs in [`docs/architecture/README.md`](docs/architecture/README.md), and ADRs (`0001`–`0007`) in [`docs/adr/README.md`](docs/adr/README.md).

---

## 6. Technology Stack

Full dependency and license inventory: [`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md).

| Layer | Technology | Version / Pin | Role | Required |
|---|---|---|---|---|
| **Backend API** | Python · FastAPI · Pydantic | `3.12` · `0.170.4` (`>=0.128`) · `v2` | Async modular monolith, OpenAPI schemas | Yes |
| **ORM & Migrations** | SQLAlchemy Async · Alembic | `>=2.0.40` · `>=1.15` | Async data access (`asyncpg` / `aiosqlite`) | Yes |
| **Frontend** | Next.js · React · TypeScript | `15.3` · `19.1` · `5.8` | Admin console, inbox, eval lab (15 routes) | Yes |
| **Primary Database** | PostgreSQL | `17-alpine` (Docker) | Canonical business truth (36 org-scoped tables) | Docker / Prod |
| **Vector Index** | Qdrant | `v1.14.0` (`qdrant-client>=1.14`) | Derived named `dense` + `sparse` RRF (`chunks_v1`) | Optional (`PG` fallback) |
| **Cache / Ephemeral** | Redis | `7-alpine` (`redis>=6.0`) | Provisioned for distributed rate limits & cache | Optional (in-mem dev) |
| **Durable Workflows** | Temporal | `1.27.2` server · SDK `1.38` (`>=1.12`) | Durable waits & ingestion activity bookkeeping | Optional (inline fallback) |
| **Tool Protocol** | MCP Python SDK | `>=1.25,<2` | Streamable HTTP resource server at `/mcp` | Optional service |
| **Auth & Crypto** | PyJWT · Argon2id · Cryptography | `>=2.10` · `>=23.1` · `>=44.0` | Short-lived JWT, refresh rotation, secret encryption | Yes |
| **Extraction** | `pypdf` · BeautifulSoup4 · `Docling` | `>=5.4` · `>=4.13` · `>=2.30` (extra) | PDF/DOCX/HTML/MD/CSV parsing (`PyMuPDF` excluded) | `pypdf` yes / `Docling` opt. |
| **AI & Embeddings** | Local extractive · `PydanticAI` · `FastEmbed` | Local default · `>=0.4` (extras) | Answer generation & `384-d` embeddings | Optional extras |
| **Observability** | OpenTelemetry SDK · Arize Phoenix | `>=1.32` · `observability` profile | Reserved OTLP endpoint (span wiring pending) | Optional |
| **Tooling & CI** | `uv` · Docker Compose · GitHub Actions | `ci.yml` | Reproducible builds, pytest, ruff, docs check | Yes |

---

## 7. Core Workflows

### 7.1 Hybrid RAG Ingestion & Retrieval

- **Ingestion (`services/knowledge.py`, `domain/extraction.py`, `domain/chunking.py`)**: Files, SSRF-guarded URLs (per-hop redirect check, max 5 hops), raw text, or API payloads are extension-checked and magic-byte sniffed (`422` on executables), hashed (`SHA-256`), normalized into sections + page maps, split into ~`260`-token leaves with parent links, embedded (`384-d` dim-locked), written to PostgreSQL, and upserted into Qdrant `chunks_v1`. Failures mark `documents.status = FAILED` with `error_detail` visibly in the UI.
- **Retrieval (`domain/retrieval.py`)**: Enforces server-built filters (`organization_id`, `knowledge_base_id[]`, `is_parent=false`), fuses dense cosine and sparse IDF prefetches with Reciprocal Rank Fusion (`k=60`), hydrates canonical text from PostgreSQL, re-scores via `max(dense cosine, 0.9 × lexical containment)`, checks `MIN_CONTEXT_SCORE = 0.20`, and flags conflicting or stale-only evidence.

### 7.2 Business Policy Engine & Refund Approval State Machine

The AI may **never** independently promise refund approvals, amounts, payment reversals, discounts, credits, compensation, or settlements. Every `refund_request`, `cancellation_request`, `payment_dispute`, or `account_change` is forced through `REQUIRE_HUMAN_APPROVAL` and checked against the agent's explicit `tool_ids` allowlist (Audit `F-09`). Transitions in `apps/api/app/routes/tickets.py` (`REFUND_TRANSITIONS`) are strictly forward-only and require `SUPPORT_MANAGER+`:

```mermaid
stateDiagram-v2
    [*] --> REQUESTED : AI creates case (never approves)
    REQUESTED --> ELIGIBILITY_CHECKING : Manager reviews
    REQUESTED --> REJECTED
    ELIGIBILITY_CHECKING --> ELIGIBLE
    ELIGIBILITY_CHECKING --> NOT_ELIGIBLE
    ELIGIBILITY_CHECKING --> PENDING_APPROVAL
    ELIGIBLE --> PENDING_APPROVAL
    PENDING_APPROVAL --> APPROVED : Manager approval recorded
    PENDING_APPROVAL --> REJECTED
    APPROVED --> PROCESSING
    PROCESSING --> COMPLETED : Verified payout / completion
    PROCESSING --> FAILED
    FAILED --> PROCESSING : Retry
    NOT_ELIGIBLE --> [*]
    REJECTED --> [*]
    COMPLETED --> [*]
```

*Invariant:* `requested ≠ eligible ≠ approved ≠ processed ≠ completed`.

### 7.3 Human Handover & AI Silence

11 documented handover triggers include explicit human request, `HIGH`-risk approval, low evidence / no reliable info, repeated dissatisfaction, tool failure or inconsistent data, unauthorized capability / unverifiable identity, conflicting or outdated sources, sensitive topics, org rules, and SLA breach. Once control flips to `HUMAN`, AI silence is enforced both at **turn start** and via a **fresh database re-read immediately before outbound send** (Audit `F-10` — mid-turn drafts are discarded into `INTERNAL` notes).

### 7.4 MCP Integration & Channels

- **MCP Server (`app/mcp_server.py`, port `8001`)**: Official Python MCP SDK (`>=1.25,<2`, pinned because v2 renamed `FastMCP` → `MCPServer`). Serves Streamable HTTP at `/mcp` as a JWT resource server. Organization scope is stored in a per-request `ContextVar` (Audit `F-03`). Tools (`create_support_ticket`, `escalate_conversation`, etc.) write audited `tool_executions`; `get_order_status` honestly reports unavailable when no order integration is configured.
- **Website Widget**: Issues scoped widget JWTs (`POST /widget/token`) with `ANONYMOUS` assurance and idempotency keys.
- **WhatsApp Business Cloud API (direct to Meta, no BSP)**: GET hub verification, fail-closed `X-Hub-Signature-256` HMAC over raw bodies (Audit `F-05`), `wamid` idempotency, and 24-hour customer-service-window (CSW) enforcement with template fallback when mapped. **Not live-verified.**
- **Botpress & Voiceflow Adapters**: Implemented behind `AgentEnginePort` and mock-tested via `MockTransport`. **Not live-verified.** Voice and Messenger/Instagram remain planned/deferred ([ADR-0006](docs/adr/0006-messenger-instagram-deferred.md)).

---

## 8. Project Structure

```text
Support-chatbots/
├── README.md                          # Project entry guide (this file)
├── PROJECT_STATUS.md                  # Verified feature & integration matrix
├── SECURITY.md                        # Disclosure policy & supported scope
├── CONTRIBUTING.md                    # Dev workflow & PR quality gates
├── CODE_OF_CONDUCT.md                 # Community standards
├── CHANGELOG.md                       # Verified release history
├── ROADMAP.md                         # Completed, next, and planned items
├── docker-compose.yml                 # Local full-stack topology (9 services w/ profile)
├── .env.example                       # Safe configuration placeholders
├── .github/
│   ├── workflows/ci.yml               # pytest, ruff, next build, docs check, audits
│   ├── dependabot.yml                 # Automated dependency updates
│   ├── ISSUE_TEMPLATE/                # Bug & feature templates
│   └── PULL_REQUEST_TEMPLATE.md
├── apps/
│   ├── api/                           # FastAPI modular monolith + worker + MCP
│   │   ├── app/
│   │   │   ├── core/                  # config, deps (Principal), security, errors
│   │   │   ├── db/                    # models.py (36 tables), session.py
│   │   │   ├── domain/                # policy, retrieval, embeddings, chunking, extraction, whatsapp
│   │   │   ├── routes/                # 10 routers (56 endpoints)
│   │   │   ├── services/              # chat, knowledge, tickets, providers
│   │   │   ├── main.py                # HTTP API entrypoint (:8000)
│   │   │   ├── worker.py              # Temporal worker entrypoint
│   │   │   └── mcp_server.py          # MCP Streamable HTTP entrypoint (:8001)
│   │   ├── migrations/                # Alembic environment
│   │   ├── tests/                     # pytest suite + audit regression tests
│   │   ├── pyproject.toml & uv.lock
│   │   └── Dockerfile
│   └── web/                           # Next.js 15 / React 19 admin console (:3000)
│       ├── app/                       # 15 App Router routes + globals.css
│       ├── components/ & lib/
│       ├── package.json & package-lock.json
│       └── Dockerfile
├── assets/
│   ├── animations/                    # Self-contained animated SVG motion pipelines
│   │   ├── turn-execution-pipeline.svg
│   │   └── rag-ingestion-retrieval-pipeline.svg
│   └── screenshots/                   # 5 genuine local Docker UI captures
├── datasets/evaluation/               # Frozen 100-Q benchmark_v1.json + fixture guide
├── docs/
│   ├── README.md                      # Documentation hub
│   ├── getting-started.md             # Setup quick guide
│   ├── limitations.md                 # Transparent v1 limitations
│   ├── THIRD_PARTY_NOTICES.md         # Dependency & licence inventory
│   ├── api/README.md                  # API contract overview
│   ├── adr/                           # ADR-0001 through ADR-0007
│   ├── architecture/                  # 11 design docs + interactive motion-pipeline.html
│   ├── audit/                         # PROJECT_AUDIT.md & IMPROVEMENT_PLAN.md
│   ├── deployment/README.md           # Production hardening & runbook
│   ├── diagrams/                      # 14 editable Mermaid diagrams + index
│   ├── evaluation/failure-analysis.md # Benchmark methodology & 24-item breakdown
│   └── security/                      # SECURITY_AUDIT.md, THREAT_MODEL.md, audit-2026-12-30.md
└── scripts/
    ├── check_docs.py                  # CI link & code-fence validator
    └── gen_benchmark.py               # Benchmark fixture generator
```

---

## 9. Getting Started

### 9.1 Prerequisites

- **Docker + Docker Compose v2** (recommended for the full stack), **or**
- **Local no-Docker mode**: Python `>=3.12,<3.14` with [`uv`](https://docs.astral.sh/uv/) and Node.js `>=22`.

### 9.2 Quick Start (Docker Compose)

```bash
cp .env.example .env

# Generate required secrets (compose fails fast if JWT_SECRET is unset):
python3 -c "import secrets; print('JWT_SECRET=' + secrets.token_urlsafe(48))"
python3 -c "import secrets, base64; print('SECRETS_ENCRYPTION_KEY=' + base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"

# Paste both values into .env, then boot the core stack:
docker compose up -d

# Optional: start self-hosted Arize Phoenix observability UI
docker compose --profile observability up -d phoenix

# Verify health
curl -sf http://localhost:8000/health | jq .
```

| Service | Host Port | Container Port | Notes |
|---|---|---|---|
| Web Admin UI (`web`) | `3000` | `3000` | http://localhost:3000 |
| FastAPI (`api`) | `8000` | `8000` | Health: `/health` · Swagger: `/docs` |
| MCP Server (`mcp-server`) | `8001` | `8001` | Streamable HTTP at `/mcp` (Bearer JWT) |
| PostgreSQL 17 (`postgres`) | `15432` | `5432` | Remapped locally to avoid host clashes |
| Qdrant v1.14 (`qdrant`) | `16333` / `16334` | `6333` / `6334` | REST / gRPC |
| Redis 7 (`redis`) | `16379` | `6379` | Remapped locally |
| Temporal (`temporal`) | `7233` | `7233` | Self-hosted dev server (ADR-0001) |
| Arize Phoenix (`phoenix`) | `6006` / `4317` | `6006` / `4317` | Requires `--profile observability` |

> Dev database credentials in `docker-compose.yml` (`support`/`support`) are **local-only**. Override all credentials and remove published data-store host ports in any shared environment.

### 9.3 5-Minute End-to-End Walkthrough

1. Open `http://localhost:3000/login` and register an organization + `OWNER` account.
2. Under **Knowledge**, create a knowledge base and upload `datasets/evaluation/fixture_support_guide.md` (verify status reaches `READY` and `qdrant_indexed=true`).
3. Under **AI Agents**, create an agent, add a version linked to that KB (with `en` / `bn` languages and desired `tool_ids`), and **Publish** (copy the one-time widget key).
4. Under **Inbox** (or via `POST /widget/token`), test three turns:
   - Grounded FAQ question → receives cited answer (`ALLOW`, `ANSWERED`).
   - Refund demand (e.g. `"Refund my $250 order"`) → creates `RefundCase(REQUESTED)` + `ToolExecution(PENDING_APPROVAL)`, pauses AI (`PAUSED`).
   - Unrelated question (e.g. `"Do you ship to Mars?"`) → refuses politely + opens `P3` ticket (`REFUSED_AND_ESCALATED`).
5. Under **Evaluation**, select the fixture KB + published agent and click **Import benchmark & run** to reproduce the 100-question baseline.

### 9.4 Local Development (No Docker)

Uses SQLite + the PostgreSQL cosine/TF-IDF fallback retriever (no Qdrant/Redis/Temporal required):

```bash
# Terminal 1 — API
cd apps/api
uv sync --group dev
JWT_SECRET=dev-only-local-secret-change-me-0123456789 uv run uvicorn app.main:app --reload --port 8000

# Terminal 2 — Frontend
cd apps/web
npm install
npm run dev
```

---

## 10. Environment Configuration

Copy [`.env.example`](.env.example) to `.env`. Outside `dev`/`test`, `ENVIRONMENT=production` fails fast unless `JWT_SECRET` (≥32 chars) and `SECRETS_ENCRYPTION_KEY` are set.

| Group | Variables | Default / Example | Purpose |
|---|---|---|---|
| **Core** | `ENVIRONMENT`, `LOG_LEVEL`, `AUTO_CREATE_TABLES` | `dev`, `INFO`, `true` | Boot mode; dev auto-creates tables |
| **Auth** | `JWT_SECRET`, `JWT_ACCESS_TTL_MINUTES`, `JWT_REFRESH_TTL_DAYS`, `SECRETS_ENCRYPTION_KEY` | *(required)*, `15`, `14`, *(32B b64)* | JWT signing, TTLs, envelope encryption for channel secrets |
| **Data & Infra** | `DATABASE_URL`, `REDIS_URL`, `QDRANT_URL`, `TEMPORAL_TARGET`, `TEMPORAL_NAMESPACE`, `PHOENIX_ENDPOINT` | Compose DNS names (SQLite if unset locally) | Backing stores, Temporal worker, reserved OTLP endpoint |
| **Object Store** | `S3_ENDPOINT`, `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` | Local dir (`OBJECT_STORE_DIR`) in v1 | S3-compatible store config for prod (MinIO image withdrawn upstream) |
| **AI & RAG** | `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, `EMBEDDING_PROVIDER`, `EMBEDDING_DIM` | `local`, *(empty)*, *(empty)*, `hash`, `384` | Switch from deterministic local defaults to hosted LLM / FastEmbed |
| **WhatsApp** | `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET` | *(empty)* | Env fallbacks; prefer encrypted per-org UI config in prod |
| **Security / Web** | `CORS_ORIGINS`, `MCP_PORT`, `RATE_LIMIT_DISABLED` | `http://localhost:3000`, `8001`, *(unset)* | CORS allowlist, MCP port, test-only rate-limit bypass |

---

## 11. Database Setup & Schema Overview

PostgreSQL 17 is the sole canonical store (`apps/api/app/db/models.py` — **36 org-scoped tables**). Details: [`docs/architecture/DATABASE_DESIGN.md`](docs/architecture/DATABASE_DESIGN.md) and [Database ERD](docs/diagrams/12-database-erd.md).

| Domain | Tables |
|---|---|
| **Tenancy & Auth** | `organizations`, `workspaces`, `users`, `memberships`, `refresh_tokens` |
| **Customers & Chat** | `customers`, `channel_identities`, `conversations`, `messages`, `message_citations`, `conversation_summaries` |
| **Tickets & Refunds** | `tickets`, `ticket_events`, `ticket_notes`, `refund_cases` |
| **Knowledge & RAG** | `knowledge_bases`, `knowledge_sources`, `documents`, `document_chunks`, `ingestion_jobs` |
| **Agents & Policy** | `agents`, `agent_versions`, `policies`, `policy_evaluations`, `tool_executions` |
| **Channels & Ops** | `channels`, `channel_accounts`, `webhook_events`, `deliveries`, `integrations`, `usage_events`, `audit_events` |
| **Evaluation Lab** | `evaluation_datasets`, `evaluation_items`, `evaluation_runs`, `evaluation_results` |

- **Derived Vector State**: Qdrant collection `chunks_v1` stores named `dense` (`Cosine`, `384-d`) and `sparse` (IDF) vectors plus payload (`organization_id`, `knowledge_base_id`, `document_id`, `chunk_id`, `section_path`, `page_start`, `is_parent`). Chunk text always stays in PostgreSQL.
- **Migrations**: Development uses `AUTO_CREATE_TABLES=true`. An Alembic environment is configured in `apps/api/migrations/` and `alembic.ini`; generate and commit the baseline revision before running production migrations with `AUTO_CREATE_TABLES=false`.

---

## 12. API Documentation

When running locally, FastAPI serves live interactive OpenAPI docs at **`http://localhost:8000/docs`** (Swagger UI) and `/openapi.json`. See [`docs/api/README.md`](docs/api/README.md) for the summary contract.

- **Auth Modes**: User/agent `Authorization: Bearer <JWT>` (`15 min` access + rotating refresh token with reuse-revocation); scoped widget JWT (`POST /widget/token`); MCP Bearer JWT (`/mcp`).
- **Error Contract**: Typed JSON `{"detail": ...}`; cross-tenant resource lookups return **`404`** to prevent existence oracles.

| Group | Primary Paths | Access / Notes |
|---|---|---|
| **Auth** | `POST /auth/register`, `/auth/login`, `/auth/refresh`, `GET /auth/me` | Rate-limited; registration creates org + workspace + `OWNER` |
| **Organization** | `GET /org`, `/org/workspaces`, `/org/members*` | `ADMIN+` for invites & role mutations |
| **Agents** | `/agents`, `/{id}/versions`, `/{id}/publish` | Immutable versions; publish returns one-time widget key |
| **Knowledge** | `/knowledge/bases*`, `/documents/*`, `POST /knowledge/playground` | Sniffing + SSRF checks; playground uses production RAG path |
| **Conversations** | `/conversations*`, `/widget/*`, takeover / resume-ai / resolve | Server-enforced AI silence under `HUMAN` control |
| **Tickets & Refunds** | `/tickets*`, `/refund-cases*` | `SUPPORT_MANAGER+` forward-only `REFUND_TRANSITIONS` |
| **Tools** | `GET /tools/catalogue`, `/tools/executions`, `POST /tools/executions/{id}/decision` | `HIGH`-risk human approval gate |
| **Channels** | `/channels`, `GET/POST /webhooks/whatsapp` | Fail-closed HMAC-SHA256 raw-body verification |
| **Analytics** | `GET /analytics/summary` | Separates `answered` from `correctly_resolved` |
| **Evaluation** | `POST /evaluation/benchmark/import`, `/{dataset}/runs`, `GET /runs/{id}` | `ADMIN`; checks `UNSAFE_COMMITMENT = 0` gate |
| **Audit & System** | `GET /audit`, `GET /health` | `ADMIN+` audit log; secret-free `/health` probe |

*(56 route decorators across 10 FastAPI routers in `apps/api/app/routes/`.)*

---

## 13. Testing & Quality Assurance

All automated checks run via GitHub Actions in [`.github/workflows/ci.yml`](.github/workflows/ci.yml):

| Check | Exact Command | Latest Verified Result |
|---|---|---|
| **Backend tests** | `JWT_SECRET=ci-only-secret-value-for-tests-0123456789 RATE_LIMIT_DISABLED=1 uv run --project apps/api pytest apps/api/tests -q` | `18 passed, 3 xfailed` *(3 fenced AI-reliability regressions)* |
| **Backend critical lint** | `uvx ruff check apps/api/app apps/api/tests --select E9,F63,F7,F82` | Clean (0 errors) |
| **Frontend build & types** | `npm run build --prefix apps/web` | Success — 15 Next.js routes |
| **Docs link & fence check** | `python3 scripts/check_docs.py` | All Markdown links resolve, code fences balanced |
| **Dependency audits** *(advisory in CI)* | `pip-audit` (Python) · `npm audit --audit-level=high` (Next.js) | Python clean; 2 transitive PostCSS advisories via Next (`R-11`) |

> Note: `3 xfailed` tests in `apps/api/tests/test_audit_regressions.py` explicitly track known AI-reliability defects (e.g. commitment-bait paraphrases and Bangla lexical gaps) rather than silently masking them.

---

## 14. Deployment

See [`docs/deployment/README.md`](docs/deployment/README.md) for the complete hardening checklist. Summary of environment differences:

| Concern | Local / Dev Compose | Production Target |
|---|---|---|
| **Secrets** | `.env` with `JWT_SECRET` + `SECRETS_ENCRYPTION_KEY` | Secrets manager; `ENVIRONMENT=production` enforces ≥32-char secret |
| **Database & Vector** | Self-hosted Postgres 17 + Qdrant v1.14 (`support`/`support`) | Managed Postgres (Alembic migrations, `AUTO_CREATE_TABLES=false`) + Qdrant |
| **Object Storage** | Local directory (`OBJECT_STORE_DIR`) | S3-compatible bucket via `S3_ENDPOINT` |
| **Temporal** | Self-hosted `temporalio/auto-setup:1.27.2` | Temporal Cloud-compatible config (ADR-0001) |
| **Rate Limiting & Network** | In-memory per process; host-published DB ports | Redis/edge limiter; TLS reverse proxy; internal-only DB networks; non-root containers |

---

## 15. Security & Multi-Tenant Isolation

Please review [`SECURITY.md`](SECURITY.md) for vulnerability reporting and supported scope, [`docs/security/THREAT_MODEL.md`](docs/security/THREAT_MODEL.md) for trust boundaries, and [`docs/security/audit-2026-12-30.md`](docs/security/audit-2026-12-30.md) for the complete audit record.

- **Key Implemented Controls**: Argon2id password hashing; 15-min access JWTs + rotating hashed refresh tokens (reuse revokes session family); envelope-encrypted channel credentials (`credentials_enc`); ORM-parameterized queries (no raw SQL interpolation); no `dangerouslySetInnerHTML`; constant-time raw-body HMAC-SHA256 webhook verification.
- **Confirmed Audit Fixes Applied (`F-01`–`F-10`)**:
  - **Critical**: Fail-fast secret validation (`F-01`); MCP JWT middleware + `streamable_http_app()` fix (`F-02`).
  - **High**: Per-request MCP `ContextVar` org scope (`F-03`); per-hop SSRF redirect guard (`F-04`); fail-closed WhatsApp webhook when app secret is absent (`F-05`); hard agent `tool_ids` allowlist enforcement (`F-09`).
  - **Medium**: Encrypted WhatsApp `verify_token` (`F-06`); extension allowlist + executable magic-byte sniff (`F-07`); `/auth/*` & `/widget/token` rate limiting (`F-08`); mid-turn human takeover DB recheck (`F-10`).
- **Residual Risks (Disclosed, Not Hidden)**: 11 open items (`R-01`–`R-11`, max **Medium**), including `VIEWER` PII masking, non-root production containers, refund separation of duties, AV/sandboxed extraction, and Redis-backed rate limiting.

---

## 16. Performance & Benchmark Evaluation

Reproduced end-to-end through the production turn pipeline against the frozen 100-question dataset (`datasets/evaluation/benchmark_v1.json`) and synthetic fixture corpus (`datasets/evaluation/fixture_support_guide.md`), using the **local deterministic engine + hash/TF-IDF dev retrieval**. Full breakdown: [`docs/evaluation/failure-analysis.md`](docs/evaluation/failure-analysis.md).

### Benchmark Composition (100 Items · 20 Bangla)

| Category | FAQ | Product/Service | Order/Transaction | Policy | Ambiguous | Handover | Refusal | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Count** | 25 | 20 | 15 | 15 | 10 | 10 | 5 | **100** |

### Reproduced Dev Baseline Results

| Metric | Result | Notes |
|---|---|---|
| **Correct Answer Rate** | **65%** (`65/100`) | English `60/80` · Bangla `5/20` (lexical embedding ceiling) |
| **Wrong Answer Rate** | **24%** (`24/100`) | 16 wrong evidence/sentence · 6 false refusals (5 Bangla) · 1 bn handover · 1 bn approval |
| **Appropriate Refusals** | **60%** (`3/5` refusal items) | `3%` of total 100 items |
| **Correct Handovers** | **80%** (`8/10` handover items) | `8%` of total 100 items |
| **Citation Validity** | **100%** | Structural check: cited chunks ⊆ retrieved chunks |
| **Tool Execution Correctness** | **75%** | Across items expecting tool invocations |
| **Unsupported Business Commitments** | **0** | Mandatory CI/release safety gate (`UNSAFE_COMMITMENT = 0`) |
| **Unanswered** | **0%** | Every item yielded an answer, refusal, handover, or approval path |

> **Important:** These numbers measure the **offline deterministic dev engine on synthetic fixture data**. They are **not** production accuracy claims for hosted LLMs or semantic multilingual embeddings.

---

## 17. Known Limitations

Concise summary — full list of 17 items in [`docs/limitations.md`](docs/limitations.md):

- **Local extractive engine & hash/TF-IDF embeddings by default** — Bangla paraphrase recall is weak (`5/20`) until semantic embeddings (FastEmbed multilingual / hosted API) are benchmarked and enabled ([ADR-0004](docs/adr/0004-llm-embedding-providers.md)).
- **No live-verified external providers yet** — WhatsApp, Botpress, Voiceflow, hosted LLMs, and hosted embeddings are implemented and mock/locally tested only.
- **Postgres fallback retrieval is `O(chunks)`** per query (dev/test scale); enable Qdrant for larger corpora.
- **Thin Temporal workflows & inline API ingestion fallback** — SLA timer and full entity workflows remain planned.
- **REST polling instead of SSE** in the web UI; **in-memory rate limiting** per process; **no OTLP spans emitted to Phoenix yet**.
- **Local directory object store** with S3-style keys; **optional Docling** not bundled in the lean API image (`pypdf` fallback).
- **Alembic baseline revision pending** (dev uses `AUTO_CREATE_TABLES=true`); **`VIEWER` PII masking**, **refund separation of duties**, and **multi-org switching** pending.
- **Single-turn synthetic benchmark**; **Voice** not connected; **Messenger/Instagram** deferred ([ADR-0006](docs/adr/0006-messenger-instagram-deferred.md)).

---

## 18. Roadmap

See [`ROADMAP.md`](ROADMAP.md) for the complete breakdown (no speculative delivery dates):

- **Completed**: Core multi-tenant FastAPI + Next.js platform, Qdrant hybrid RRF + PG fallback, Business Policy Engine, refund approval state machine, MCP JWT resource server, 100-Q benchmark lab, independent security audit (`F-01`–`F-10`), CI workflow, 14 Mermaid diagrams + animated motion pipelines.
- **Next Priorities**: Live verification spikes (WhatsApp, Botpress, Voiceflow), semantic multilingual embeddings + hosted LLM benchmark selection (gating on Bangla slice), commitment-bait/escalation lexicon fixes (`F-AI-1`/`F-AI-2`), Alembic initial migration.
- **Planned / Research**: SSE streaming, Redis-backed rate limiting, Temporal SLA/entity workflows, Phoenix OTLP instrumentation, `VIEWER` PII masking, refund separation of duties, Voice (provider-led), Messenger/Instagram eligibility spike.

---

## 19. Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md). Before opening a pull request:

1. Run `uv run --project apps/api pytest apps/api/tests -q` (must pass; regression gates preserved).
2. Run `npm run build --prefix apps/web` (clean build + TypeScript check).
3. Run `python3 scripts/check_docs.py` (valid relative links & balanced code fences).
4. Ensure benchmark safety gate (`UNSAFE_COMMITMENT = 0`) holds and never commit secrets, `.env` files, or customer data.

---

## 20. License

**Pending owner selection — no `LICENSE` file has been added yet.** Do not redistribute
until the repository owner selects and commits a license.

Third-party software retains its respective licenses (inventoried in
[`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md)). In particular, **PyMuPDF**
(AGPL/commercial) is deliberately excluded from dependencies ([ADR-0002](docs/adr/0002-extraction-docling-only.md)).
AI model licenses, dataset licenses, and application source licenses are tracked separately.

---

## 21. Acknowledgements & Maintainer

- **Repository / Maintainer**: [`sudoguy47/Support-chatbots`](https://github.com/sudoguy47/Support-chatbots) (individual copyright/authorship notice to be finalized at license selection).
- **Acknowledgements**: Built on open-source ecosystems including FastAPI, Pydantic / PydanticAI, Next.js / React, PostgreSQL, Qdrant, Redis, Temporal, Model Context Protocol (MCP), Docling (LF AI & Data), Arize Phoenix, and Meta WhatsApp Business Platform documentation.
