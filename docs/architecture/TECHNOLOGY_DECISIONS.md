# 10. Technology Decisions

Status: **Owner-approved (D1–D7) 2026-12-30** · v1.0 · Sources verified against official docs on this date.
Anything marked ⚠️ must be re-verified at the moment of adoption (prices/plans change).
Trustworthy-AI product requirements (policy engine, risk levels, refusal semantics,
100-question benchmark) are integrated in §§10.6 and the linked architecture docs; the
updated architecture set is pending final review — implementation has **not** started.

## 10.1 Stack summary

| Layer | Choice | Why (one line) |
|---|---|---|
| Web | Next.js + React + TS, Tailwind, shadcn/ui, TanStack Query | enterprise SaaS conventions, type-tight API contracts |
| Realtime | SSE (inbox + widget streaming) | one-way server→client is our actual need; simpler than WS, proxies well |
| API | Python 3.12+, FastAPI, Pydantic v2 | FastAPI ≥0.128 requires Pydantic v2; typed boundaries end-to-end |
| DB | PostgreSQL + SQLAlchemy 2 (async, `Mapped[]`) + Alembic | truth store, RLS later, mature migrations |
| Vectors | Qdrant (named dense+sparse vectors, RRF) | hybrid in one query, payload filtering, self-hostable |
| Cache/coordination | Redis | rate limits, idempotency cache, SSE fan-out — never truth |
| Objects | S3 API (MinIO local) | originals, extracted docs, raw webhooks |
| Agent | PydanticAI (provider strings: `openai:…`, `anthropic:…`, `google:…`, `ollama:…` ⚠️ per-model verify) | typed deps/tools/output, per-run tool filtering, provider independence |
| Workflows | Temporal self-hosted in compose (dev), Cloud-compatible (prod) — ADR-0001 (Python SDK 1.38.x ⚠️) | durable human/time waits, ingestion progress/retries (§TOOL §6.5) |
| MCP | Official Python MCP SDK v2 ⚠️ pinned, Streamable HTTP | spec 2026-07-28; conformance pinned in CI |
| Frontend↔API contracts | OpenAPI → generated TS types | one source of truth |
| Observability | OpenTelemetry → Arize Phoenix **self-hosted** (ADR-0007) + structured JSON logs | traces for agent/RAG/tool paths; PII-safe defaults |
| Auth | Email + Argon2id + JWT (access/rotating refresh), IdP/SSO/MFA-extensible (ADR-0005) | no vendor lock-in at v1; `auth_assurance` feeds policy engine |
| Tooling | `uv` (workspaces), Docker Compose, GitHub Actions | reproducible builds/tests |
| Extraction | Docling (MIT) only for v1 + lightweight port; PyMuPDF only on measured need + licence (ADR-0002) | legal-by-default |
| Embeddings | port: FastEmbed local (dev) / hosted APIs (prod choice via eval) | dimension-locked profiles |

## 10.2 Provider facts that shaped the design (verified 2026-12-30)

**WhatsApp Business Platform (Meta Cloud API).** Per-delivered-message pricing by
category×market since 2025-07-01 (marketing/utility/authentication templates always
billable; service replies in an open 24h CSW historically free, with a documented
Oct-2026 change to utility-in-CSW pricing type — record provider fields, don't assume).
Free-form messages only inside the 24h customer-service window; pre-approved templates
outside it. Webhook: GET `hub.verify_token` handshake, POST `X-Hub-Signature-256`
HMAC-SHA256 of the raw body. → Design: CSW check + template policy in adapter (§CHANNEL §5.3).

**Botpress.** Chat API reaches only the Chat integration (not WhatsApp/Webchat history);
Runtime API needs bot/integration auth (PAT/IAK). Pricing changed May 2026 to
**per-conversation** (≥2 user messages): Free $0/100 conv, Plus $150/mo billed annually
(250 incl., +$65/100), Team $750/mo (1,500 incl.) ⚠️; AI spend bundled per conversation.
→ Design: Chat-API proxy first, spike-gated (§CHANNEL §5.4); meter initiated conversations.

**Voiceflow.** Plan fee + credits: chat $0.005/message, phone $0.05/min + per-model LLM
tokens (published credits table) ⚠️; Free plan = one-time credits (not production);
plan list prices not published (in-dashboard/quote). KB Query API
`POST realtime-api.voiceflow.com/v1/stable/knowledge-base/query` (chunks or synthesised).
→ Design: Conversations API engine port; explicit metering; no plan price quoted in-product.

**Temporal.** Cloud: Developer from $0 (+usage ~$50/M actions ⚠️ + storage/support %),
Business ≥$500/mo; namespaces default 500 APS. Self-hosted: OSS server + your DB, free,
ops-heavy. Python SDK 1.38.x current ⚠️. → **D1 approved: self-hosted in compose (dev), Cloud-compatible (prod)** — ADR-0001.

**MCP.** Spec revision 2026-07-28: OAuth 2.1 resource-server model (RFC 9728 PRM,
RFC 9207 `iss` validation, CIMD preferred over DCR), tools/list may vary by auth scopes.
Python SDK v2 (`uv add "mcp[cli]"`). → Pin + conformance tests (§TOOL §6.6). ⚠️

**PydanticAI.** `Agent(model, output_type=…, deps_type=…)`, `@agent.tool` with
`RunContext[Deps]`, `Tool(prepare=…)` for per-run filtering, Toolsets, structured
outputs via output tools. → Fit for permissioned dynamic toolsets (§TOOL §6.2). ⚠️ verify
model-string formats at pin time.

**Qdrant.** `query_points` with `Prefetch` (dense `Document`/vector + sparse BM25
`TextQuery`) → `FusionQuery(Fusion.RRF)`; default RRF k=2 vs paper ≈60 — tune on golden
data. → §RAG §4.6.

**FastAPI/Pydantic.** FastAPI 0.128 dropped `pydantic.v1`; Python 3.14 requires v2.
Use `ConfigDict(from_attributes=True)`, separate input/output schemas. → §10.1.

**Docling vs PyMuPDF.** Docling MIT, broad formats, heavy Torch footprint/cold start;
PyMuPDF AGPL-3.0/commercial, fast, PDF-centric. → Extractor port, Docling default (§RAG §4.2).

**Phoenix.** OTLP-native tracing (`phoenix.otel` / OpenInference), pre-built evaluators
incl. PII detection, datasets/experiments. → Observability + sampled online eval (§9.3).

## 10.3 Alternatives considered and rejected (for now)

| Alternative | Why not (now) |
|---|---|
| Microservices per module | ops overhead ≫ benefit at this scale; modular monolith keeps the option |
| Celery instead of Temporal | no durable human-wait primitives; revisit trigger recorded in ADR-0001 |
| WebSockets everywhere | SSE covers inbox/streaming; WS only if widget typing/presence demands |
| pgvector instead of Qdrant | hybrid/RRF/filtering ergonomics worse; Qdrant is rebuildable derived state |
| LangGraph/LangChain as agent core | PydanticAI gives typed deps/output + provider independence with less framework mass |
| BSP for WhatsApp (Twilio/360dialog…) | extra per-message margin + lock-in; direct Cloud API is the documented path |
| Building Botpress custom integration first | Chat API spike may suffice; integration build is a separate estimate |
| Custom telephony/ASR/TTS | bought via Voiceflow Voice (§CHANNEL §5.7) |
| Start with RLS on day 1 | pooling/background-job interactions; phased with tests (§DATABASE §2.1) |

## 10.4 ADR register (`docs/adr/`)

**Accepted 2026-12-30** (owner decisions D1–D7 — see `docs/adr/README.md`):
ADR-0001 Temporal hosting · ADR-0002 Docling-only extraction · ADR-0003 Botpress Chat API
spike first · ADR-0004 LLM/embedding providers by measurement · ADR-0005 Email+JWT auth
(IdP-extensible) · ADR-0006 Messenger/Instagram deferred · ADR-0007 Phoenix self-hosted.

Planned at Phase 2 kickoff (design already fixed in §10.3, record formally then):
modular monolith + worker entrypoints · Qdrant shared collections + embedding
profiles/generations · AgentEnginePort ownership matrix · SSE over WebSocket · MCP
resource-server auth (OAuth 2.1) + SDK pinning · secrets envelope encryption + KMS choice.

## 10.5 Owner decisions D1–D7 (approved 2026-12-30)

| # | Decision | Approved choice | ADR |
|---|---|---|---|
| D1 | Temporal hosting | **Self-hosted in Docker Compose for dev; architecture Cloud-compatible for production** (no self-host-only features) | ADR-0001 |
| D2 | Extraction | **Docling only for v1.** PyMuPDF only if extraction evaluation shows concrete need **and** licence route settled | ADR-0002 |
| D3 | Botpress depth | **Chat API proxy spike first (Phase 9 gate).** Custom integration only if spike fails requirements | ADR-0003 |
| D4 | LLM/embeddings | **Configurable.** Hosted LLM + local FastEmbed for dev; production providers selected from measured evaluation results; bn/en multilingual capability is a hard filter | ADR-0004 |
| D5 | Authentication | **Email + JWT first**, behind principal interfaces extensible to external IdP/SSO/MFA; validate in Phase 3 (incl. MCP resource-server flow) | ADR-0005 |
| D6 | Messenger/Instagram | **Deferred** until Meta eligibility/access verified via Phase 11+ spike; no dates promised | ADR-0006 |
| D7 | Phoenix hosting | **Self-hosted initially** (on-prem/in-cluster for prod v1); PII-safe trace defaults | ADR-0007 |

## 10.6 Trustworthy-AI requirements — architectural decisions (mandatory)

Primary success metric: **Trustworthy Resolution** — solve what the AI is authorized and
capable of solving; safely refuse or hand over everything else, measurably.

1. **Business Policy Engine is a server-side module (`policy`)** sitting between intent
   detection and any tool execution or consequential customer statement. Pipeline is
   normative (TOOL doc §6.3): Intent → Identity verification → Policy check → Permission
   check → Approval (if required) → Tool execution → **Verified result** → Customer
   response. The LLM cannot bypass, reorder, or self-approve any step.
2. **Action risk levels** LOW / MEDIUM / HIGH (TOOL doc §6.1) gate verification strength
   and approval requirements. HIGH (refunds, cancellations, payment/account changes,
   financial commitments, sensitive-PII ops) requires verified identity + policy permit
   + (by default) human approval, and a **verified tool result** before any
   customer-facing confirmation.
3. **No unauthorized business commitments.** The AI must never independently promise
   refund approval/amounts, payment reversals, compensation, discounts, free products,
   account credits, or settlements. Requested ≠ eligible ≠ pending approval ≠ approved ≠
   processed ≠ completed — financial/legal states exist only as explicit state machines
   in Postgres (DATABASE doc §2.3 `refund_cases` et al.), updated only by verified tool
   results or human decisions. A customer asking is never evidence of approval.
4. **Verified claims only.** Every factual customer-facing claim has a provenance class —
   trusted retrieved source (cited), live authorized-tool result, customer-provided, or
   inference — and inferences are never presented as verified results (CONVERSATION §3.4,
   RAG §4.7). Conflicting or outdated sources trigger refusal/escalation, not a silent pick.
5. **Refusal & handover are first-class correct outcomes**, with typed reason codes,
   polite/brief customer language in brand tone, and full audit (HANDOFF doc §7.2/§7.9).
   Appropriate refusals/correct handovers are never scored as wrong answers (EVALUATION §9.3).
6. **Tone & language are agent-version configuration**: Professional/Friendly/Empathetic/
   Concise/Formal/brand-specific styles; **Bangla and English** supported with
   language-matching (CONVERSATION §3.12). Tone never licences false promises or
   overconfidence under uncertainty.
7. **Analytics distinguish answered-by-AI from correctly-resolved** (§9.6): resolution
   requires a verified outcome, not merely a sent reply. Wrong-answer and unanswered
   rates come from evaluation/human-labelled samples — never fabricated.
8. **Evaluation: exactly-100-question versioned benchmark** with the mandated category
   mix (25 FAQ / 20 product / 15 order / 15 policy / 10 ambiguous / 10 handover /
   5 refusal), per-item expected behaviour/citations/tools, and the eight mandated
   metrics with the mandated definitions (EVALUATION §9.4). No accuracy figure is ever
   published without an executed benchmark run behind it.
9. **Auditability is transactional**: request, response, retrieved sources, confidence/
   evaluation signals, tool calls, policy decisions, approval status, human intervention,
   and final verified result are recorded with PII-redacted retention (SECURITY §8.9).
