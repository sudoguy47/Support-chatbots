# Project Status — Release Audit (2026-12-30)

## Verified feature inventory

Classification key: **Verified** = executed locally end-to-end · **Partially tested** =
code + unit/integration tests, not every path · **Mock-tested** = transport-mocked only ·
**Configured, not live-verified** = code complete, needs external account/credentials ·
**Experimental/Thin** = present but minimal · **Planned** = designed only.

| Feature | Classification | Evidence |
|---|---|---|
| FastAPI backend (modular monolith) | **Verified** | 18 pytest tests pass + 3 xfail audit regressions; `/health` 200 in Docker |
| Next.js frontend (dashboard/inbox/tickets/agents/knowledge/channels/evaluation/audit/settings) | **Verified (build)** | `next build` 15 routes green; pages served 200 |
| PostgreSQL (SQLAlchemy 2 async) | **Verified** | Docker schema auto-created; CRUD exercised by tests + smoke |
| Qdrant hybrid dense+sparse + RRF | **Verified locally** | Docker smoke: `qdrant_indexed=true`, playground+chat via `qdrant-hybrid-rrf` |
| PostgreSQL TF-IDF/embedding fallback | **Verified** | Test suite runs with no Qdrant (fallback announced in trace) |
| Redis | **Configured, not live-verified** | In compose; code currently does not depend on it (rate limit is in-memory) |
| Temporal (self-hosted dev) | **Partially tested** | Worker polls task queue in Docker; workflow execution verified locally; workflows are thin (ingestion bookkeeping + approval-wait) — API ingestion runs inline as fallback |
| Phoenix observability | **Configured, not live-verified** | Phoenix container serves 200 (profile); OTLP instrumentation not yet emitting spans |
| MCP server | **Partially tested** | Tool functions tested; HTTP auth regression test (401 without bearer) passes after F-02 fix; protocol initialize/list/call locally |
| Conversations + widget tokens | **Verified** | Tests: grounded answer, handover silence, no-context refusal |
| Tickets + SLA fields | **Partially tested** | CRUD/status/notes tests; SLA *timers* are fields only (watchdog workflow planned) |
| Agent builder (immutable versions, publish) | **Verified** | Tests create/version/publish; widget key issued once |
| Business Policy Engine | **Verified (core paths)** | Risk/assurance/approval/refusal decisions audited; allowlist gating added in audit (F-09) |
| Refund approval workflow | **Partially tested** | REQUESTED→approval→ELIGIBILITY_CHECKING tested; COMPLETED requires human transition (by design); no live payment system |
| Human handover | **Verified (core triggers)** | Explicit-request + dissatisfaction paths tested; mid-turn race recheck added (F-10) |
| WhatsApp Cloud API adapter | **Mock/locally verified** | Signature accept/reject + fail-closed tested locally; **not live-verified** (needs Meta app/test number) |
| Botpress adapter (Chat API) | **Mock-tested** | MockTransport mapping test; not live-verified; custom integration is a gated contingency (ADR-0003) |
| Voiceflow adapter | **Mock-tested** | MockTransport interact/KB-query test; not live-verified |
| Hosted LLM (PydanticAI path) | **Configured, not live-verified** | Code path present with extractive fallback; no key exercised in tests |
| Embeddings: hash (dev) | **Verified** | Default in tests/Docker |
| Embeddings: FastEmbed / hosted | **Configured, not live-verified** | Ports implemented; extras not installed in default image (ADR-0004) |
| Docling extraction | **Configured, not live-verified** | Optional extra; fallback extractors tested (pypdf/text/HTML/CSV/DOCX-XML paths in code) |
| Evaluation lab + 100-question benchmark | **Verified** | Re-run in audit: 65% correct / 24% wrong / 0 unsafe (dev engine, synthetic fixture) |
| Voice AI | **Planned** | Designed provider-led (Voiceflow Voice); not connected |
| Messenger / Instagram | **Planned (deferred)** | ADR-0006 eligibility spike pending |
| SSE streaming | **Planned** | Designed (§3.7); UI uses REST + polling in v1 |
| External IdP/SSO/MFA | **Planned** | Email+JWT v1 behind Principal interfaces (ADR-0005) |

## Integration verification matrix

| Integration | Mock-tested | Locally verified | Externally verified |
|---|:-:|:-:|:-:|
| Qdrant dense+sparse RRF | | ✔ (Docker) | n/a (self-hosted) |
| PostgreSQL fallback | | ✔ (test suite) | n/a |
| MCP protocol + auth | ✔ (tool fns) | ✔ (401 regression + Docker 406/200 behaviour) | n/a |
| Temporal worker execution | | ✔ (polling + workflow run locally) | Cloud: ✘ |
| Phoenix tracing | | UI 200 only | ✘ (no spans yet) |
| WhatsApp webhook | ✔ (local sig tests) | ✔ (local POST handling) | ✘ (no Meta app) |
| Botpress Chat API | ✔ | | ✘ |
| Voiceflow APIs | ✔ | | ✘ |
| Hosted LLM | | fallback path only | ✘ |
| FastEmbed / hosted embeddings | | | ✘ |

## Documentation & diagrams created in this audit

Root `README.md` (24 sections) · `CONTRIBUTING.md` · `SECURITY.md` · `CHANGELOG.md` ·
`ROADMAP.md` · this `PROJECT_STATUS.md` · `docs/diagrams/` (14 Mermaid diagrams + index) ·
`docs/security/audit-2026-12-30.md` · `docs/evaluation/failure-analysis.md` ·
`docs/deployment/README.md` · `docs/limitations.md` · `docs/THIRD_PARTY_NOTICES.md` ·
GitHub Actions CI (`.github/workflows/ci.yml`) · docs checker (`scripts/check_docs.py`).
**No `LICENSE` file** — pending owner selection (README §23).

## Remaining implementation gaps (priority order)

1. Live verification spikes: WhatsApp (Meta test number), Botpress Chat API, Voiceflow — each needs real credentials.
2. Hosted LLM + semantic (FastEmbed multilingual/hosted) embedding selection via benchmark re-runs (ADR-0004); Bangla slice is the gating metric.
3. Request-side commitment-bait detection + escalation lexicon (xfail regressions F-AI-1/2).
4. SSE streaming for widget/inbox; Redis-backed rate limiting; Temporal SLA/entity workflows wired to the API.
5. Phoenix OTLP instrumentation; VIEWER PII masking; refund separation-of-duties.
6. Alembic initial revision + `AUTO_CREATE_TABLES=false` deploy path; AV scan/sandbox for extraction.
7. Voice (provider-led) and Messenger/Instagram eligibility spikes.

## Release-readiness assessment

**Classification: READY WITH DISCLOSURES** for a *public source-code release* (audit fixes
F-01…F-10 applied with regression tests; no critical findings remain open; limitations are
documented above and in `docs/limitations.md`). This is **not** a production-deployment
approval: live provider verification, semantic embeddings, and the ops hardening in
`docs/deployment/` remain gates for operating the platform with real customer data.
The repository has **not** been published, pushed, or released — that step awaits owner approval.
