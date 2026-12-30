# 1. System Architecture

Status: **D1–D7 approved 2026-12-30 (ADRs 0001–0007)** · v1.0 incl. Trustworthy-AI requirements · pending final architecture review — no implementation started

## 1.1 Design principles

1. **Modular monolith first.** One deployable API codebase (FastAPI) with clean internal
   module boundaries, plus worker entrypoints from the same codebase. Microservices are
   extracted only when a module shows independent scaling/deploy pressure. (Rejects the
   "unnecessary microservices" failure mode in the engineering rules.)
2. **Our platform owns the truth.** Postgres is the system of record for identity,
   conversations, tickets, and audit. Qdrant is a *derived* index (rebuildable). Temporal
   history is execution state, not business truth. External providers (Botpress/Voiceflow)
   are engines behind ports, never owners of customer identity or ticket state.
3. **Channels are adapters, AI is replaceable.** All inbound traffic normalises to one
   internal event type; all outbound traffic goes through a `ChannelPort`. The agent engine
   sits behind an `AgentEnginePort` with three implementations: Native (PydanticAI),
   Botpress, Voiceflow.
4. **Durable where waiting happens, synchronous where it doesn't.** A chat turn is a normal
   request (target < a few seconds). Temporal is used only for work that must survive
   restarts, wait on humans/time, or retry safely: ingestion, SLA timers, follow-ups,
   proactive sends, evaluation runs.
5. **No silent success, no fabricated data.** Every external action is recorded with its
   real provider response; analytics distinguish measured vs synthetic data by construction
   (a `data_origin` discriminator, see DATABASE_DESIGN.md).
6. **Trustworthy Resolution over response volume (mandatory product principle).** The
   primary success metric is solving what the AI is authorized and capable of solving —
   and safely refusing or handing over everything else. The Business Policy Engine
   (§TOOL §6.3, TECHNOLOGY_DECISIONS §10.6) sits server-side between intent and any
   consequential action/statement; the LLM cannot bypass it. Refusals and correct
   handovers are first-class successful outcomes, never scored as failures.
7. **Verified claims only.** Customer-facing statements derive from trusted retrieved
   sources (cited), live authorized-tool results, or the customer's own input — in that
   provenance order. Inferences are never presented as verified transaction results, and
   no financial/business commitment is stated without a verified tool result plus a
   permitting policy decision.

## 1.2 Component view

```
┌─────────────────────────────── Clients ───────────────────────────────┐
│ Admin web app (Next.js)   Website chat widget   WhatsApp users        │
│ Agent inbox (Next.js)     Botpress WebChat*     Voiceflow widget*     │
└──────┬──────────────────────┬──────────────────┬───────────────┬──────┘
       │ HTTPS (JWT)          │ HTTPS/SSE        │ Meta webhooks │ provider APIs
┌──────▼──────────────────────▼──────────────────▼───────────────▼──────┐
│                    API (FastAPI, modular monolith)                     │
│  modules: identity · organizations · conversations · tickets ·       │
│  knowledge · agents · tools · channels · integrations · analytics ·  │
│  evaluation · audit · mcp                                             │
│                                                                       │
│  Cross-cutting: authN/Z (org+role), rate limit, idempotency,          │
│  OTel tracing → Phoenix, structured logs, error envelope              │
└──┬──────────────┬──────────────┬──────────────┬────────────┬─────────┘
   │ SQLAlchemy2  │ Qdrant       │ S3/MinIO     │ Redis      │ HTTPS
┌──▼───┐      ┌───▼────┐     ┌───▼─────┐   ┌────▼───┐   ┌────▼────────┐
│ Pg   │      │ Qdrant │     │ Objects │   │ Redis  │   │ LLM/embded  │
│truth │      │ index  │     │ originals    │cache/rl│   │ providers   │
└──────┘      └────────┘     └─────────┘   └────────┘   └─────────────┘
                              ▲
┌─────────────────────────────┴─────────────────────────────────────────┐
│ Workers (same codebase, different entrypoints)                        │
│  • Temporal worker: ingestion activities, SLA/follow-up workflows,    │
│    proactive-send workflows, evaluation runs, WhatsApp retry          │
│  • Ingestion runs as Temporal activities (not a separate framework)   │
└────────────────────────────────────────────────────────────────────────┘
        │                                    │
   ┌────▼─────┐                       ┌──────▼──────────────┐
   │ Temporal │ (self-hosted in      │ MCP server          │
   │ server   │  compose, or Cloud)  │ (Streamable HTTP,   │
   └──────────┘                      │  OAuth 2.1 resource │
                                     │  server) → tools svc│
                                     └─────────────────────┘
```

\* Botpress/Voiceflow widgets are used only when an agent's engine is that provider;
the default website widget is ours and talks to our API.

## 1.3 Module map (API internal modules)

| Module | Responsibility | Owns (tables) |
|---|---|---|
| `identity` | Users, memberships, roles, sessions/tokens | users, memberships |
| `organizations` | Org CRUD, workspaces, settings, usage counters | organizations, workspaces |
| `customers` | End-customer profiles & channel identities | customers, channel_identities |
| `conversations` | Conversation + message store, turn orchestration, summaries | conversations, messages, conversation_participants, summaries |
| `tickets` | Ticket CRUD, assignment, SLA fields, history | tickets, ticket_events, ticket_notes |
| `knowledge` | Sources, ingestion jobs, chunks, retrieval, citations | knowledge_bases, knowledge_sources, documents, document_chunks, ingestion_jobs |
| `agents` | Agent configs + versions, publishing | agents, agent_versions |
| `policy` | **Business Policy Engine**: risk classification, identity-assurance checks, refusal/approval decisions, financial-commitment guardrails (§TOOL §6.3) | policies, policy_evaluations |
| `tools` | Tool registry, permission checks, execution + audit | tool_definitions (catalogue), tool_executions, refund_cases… |
| `channels` | Channel port impls (web, WhatsApp, …), webhook intake, delivery | channels, channel_accounts, webhook_events, deliveries |
| `integrations` | Botpress/Voiceflow connector configs, engine adapters | integrations |
| `orchestration` | Native PydanticAI agent, intent routing, handoff decisions | (agent_runs trace rows) |
| `analytics` | Aggregations over measured data only; **answered-by-AI vs correctly-resolved** distinction (§9.6) | (read models / views) |
| `evaluation` | Datasets, runs, metrics | evaluation_datasets, evaluation_items, evaluation_runs, evaluation_results |
| `audit` | Append-only audit events | audit_events |
| `mcp` | MCP server surface over `tools` module | (no own tables; OAuth client reg. if hosted) |

Rules: modules may import other modules' **service interfaces**, never their SQLAlchemy
models directly. Cross-module writes go through the owning service so tenancy checks live
in exactly one place.

## 1.4 Request flows

**Synchronous turn (website chat):**
`POST /widget/messages` → authN (widget token scoped to org+agent) → idempotency-key check →
persist user message → conversation service loads context → engine run (RAG + tools) →
**policy check on any consequential action/claim** → persist assistant message + citations +
tool executions + policy decisions → stream reply via SSE/REST →
emit analytics/audit. All within the request; Temporal not involved.

**Async work (ingestion, SLA):** API writes a job row + starts a Temporal workflow
(`signal-with-start` keyed by job id) → activity does extraction/embedding/indexing →
workflow updates job status / fires timers. Retries are activity-level with backoff;
workflow-level state survives worker restarts.

**Webhook (WhatsApp):** raw-body HMAC verify → persist raw event (idempotency key) →
202 immediately → background processing normalises → conversation service → same turn
pipeline → outbound via channel adapter respecting the 24h window.

## 1.5 Deployment shape (dev → prod)

- **Local/dev & demo:** one `docker-compose.yml`: web, api, worker, mcp-server, postgres,
  qdrant, redis, minio, temporal (server + UI), phoenix. `docker compose up` is the
  reproducibility acceptance test.
- **Production (D1, ADR-0001):** same images; Temporal is **self-hosted in compose for dev
  and Cloud-compatible for production** — no self-host-only features, namespaces via config;
  Cloud vs self-hosted cluster decided at go-live from measured action volume.
  Postgres/Qdrant managed or in-cluster; **Phoenix self-hosted** (D7, ADR-0007).
  No code difference between topologies — only env config.

## 1.6 Ownership matrix (who owns what) — normative

| Concern | Owner |
|---|---|
| Conversation state (canonical) | **This platform** (Postgres), regardless of engine |
| Customer identity | **This platform** (`customers` + `channel_identities`) |
| Knowledge retrieval (native agents) | **This platform** (Qdrant) |
| Knowledge retrieval (Botpress/Voiceflow agents) | Provider KB, mirrored metadata only (see CHANNEL doc §5) |
| Tool permissions & approval policy | **This platform**, always — even when Botpress/Voiceflow calls tools (they call *our* MCP/API endpoints) |
| Ticket management | **This platform** |
| Analytics (measured) | **This platform**; provider dashboards are supplementary |
| Secrets for channels/integrations | **This platform**, encrypted at rest, never sent to frontend |

## 1.7 Explicit non-goals (Phase 1–11)

Custom telephony stack; training/fine-tuning models; billing/subscription payments for our
own SaaS (usage metering only); native mobile apps; replacing provider visual builders
(Botpress/Voiceflow remain the visual layer for agents built there); Facebook Messenger /
Instagram (deferred per D6/ADR-0006 until eligibility verified); PyMuPDF extraction (D2 —
only on measured need + licence decision).
