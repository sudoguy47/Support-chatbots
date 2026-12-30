# Project Audit — 2026-12-30

Independent audit of the implementation as found, before release preparation.
Detail lives in linked documents; this file is the consolidated record.

Related: [feature status matrix](../../PROJECT_STATUS.md) ·
[security audit](../security/audit-2026-12-30.md) ·
[benchmark failure analysis](../evaluation/failure-analysis.md) ·
[release verification](../release-verification-2026-12-30.md) ·
[improvement plan](./IMPROVEMENT_PLAN.md)

## Project overview

Multi-tenant Enterprise AI Customer Support & Knowledge Intelligence Platform:
custom hybrid RAG, Business Policy Engine, permission-gated tools with human approval,
human handover, tickets/refunds, WhatsApp/Botpress/Voiceflow adapters, MCP server,
evaluation lab, measured analytics. See root `README.md` §§1–3.

## Existing architecture (actual)

Modular monolith FastAPI (`apps/api/app`: core, db, domain, routes, services) + worker
entrypoint + MCP server entrypoint from the same codebase; Next.js front-end
(`apps/web/app`); Postgres (truth), Qdrant (derived hybrid index), Redis (ephemeral,
currently unused by code paths), Temporal (thin workflows), local object directory.
Diagrams: `docs/diagrams/` (14 Mermaid files, each maps to source paths).

## Technology inventory

Python 3.12, FastAPI 0.128+/Pydantic v2, SQLAlchemy 2 async, Alembic (env only),
PostgreSQL 17, Qdrant 1.14, Redis 7, Temporal SDK 1.38, MCP Python SDK 1.x (pinned <2),
Next.js 15/React 19/TypeScript, Docker Compose, uv, Pytest, Arize Phoenix (self-hosted).
Full versions/licences: `docs/THIRD_PARTY_NOTICES.md`. Optional extras (not in default
image): Docling, FastEmbed, PydanticAI.

## Feature implementation matrix

See `PROJECT_STATUS.md` (Verified / Partially tested / Mock-tested / Configured-not-live /
Planned per feature, with evidence). Headline: core platform verified locally;
WhatsApp/Botpress/Voiceflow/hosted-LLM are mock-tested or configured-only;
voice + Messenger/Instagram are planned/deferred.

## Module-by-module analysis

- `core/` — config fail-fasts on weak secrets outside dev; deps resolve Principal from
  verified tokens (membership re-checked per request); Argon2id + JWT/refresh rotation.
- `db/` — 27 tables, org-scoped; `create_all` dev path, Alembic baseline pending.
- `domain/policy.py` — lexical intent/risk/policy decisions; server-side, audited. Strength:
  deterministic and testable. Debt: keyword lexicon (see IMPROVEMENT_PLAN AI-3/AI-4).
- `domain/retrieval.py` — Qdrant hybrid RRF primary; Postgres fallback embeds **every**
  candidate chunk per query (acceptable dev/test scale, MEDIUM scalability debt).
- `domain/extraction.py` — Docling optional; pypdf/DOCX-XML fallbacks record provenance.
- `services/chat.py` — turn pipeline with policy gate, allowlist gating, mid-turn takeover
  re-check; extractive generator is the tested default (LLM path config-gated).
- `routes/` — 56 endpoints; RBAC via dependencies; org predicates everywhere.
- `services/providers.py` — Botpress/Voiceflow transports; capability-gated, mocked-tested.
- `mcp_server.py` — JWT middleware + ContextVar org (fixed during audit).
- `worker.py` — Temporal workflows exist; API ingestion has an inline fallback.

## Database and API overview

ERD: `docs/diagrams/12-database-erd.md`; design: `docs/architecture/DATABASE_DESIGN.md`.
API groups and auth: `docs/api/README.md`. OpenAPI at `/docs` when running.

## Integration status

See the matrix in `PROJECT_STATUS.md`. No external provider has been live-verified;
claims in docs distinguish mock-tested / locally verified / configured accordingly.

## Test results (2026-12-30, this machine)

- Backend: `uv run --project apps/api pytest apps/api/tests -q -p no:warnings`
  → **18 passed, 3 xfailed** (xfails = fenced AI-reliability defects, see failure analysis).
- Frontend: `npm run build --prefix apps/web` → success, 15 routes.
- Docs: `python scripts/check_docs.py` → 49+ files valid.
- Lint: `uvx ruff check apps/api/app apps/api/tests --select E9,F63,F7,F82` → clean.
- Dependencies: pip-audit clean (Python); npm audit 2 PostCSS advisories via Next (R-11).
- Runtime: 9/9 Docker services healthy; MCP 401→200 with JWT; Temporal workflows executed.

## Security findings

10 fixed during audit (F-01…F-10, incl. 2 Critical), 11 residual documented (R-01…R-11,
max Medium). Full record: `docs/security/audit-2026-12-30.md`.

## Performance concerns

- Postgres fallback retrieval is O(chunks) embedding+cosine per query (dev/test path;
  Qdrant path is the production path when configured).
- Ingestion is inline in the API by default (Temporal activities thin) — large corpora
  will block request workers; queue depth has no backpressure signal beyond job rows.
- Benchmark latency ~30ms/item at fixture scale says nothing about production scale.
- Frontend bundle is small (103–108 kB first load) — no concern found.

## Technical debt

Intent lexicon vs structured classification · sentence-selection quality (AI-5) ·
in-memory rate limiting · Phoenix spans unwired · Alembic baseline absent ·
SSE streaming absent · customer CRUD absent · single-primary-org login.

## Missing capabilities

Voice, Messenger/Instagram, live provider verification, semantic embeddings (default),
hosted LLM as primary generator, SLA timer workflows, VIEWER PII masking,
refund separation-of-duties, Redis-backed limiting.

## Documentation gaps (closed in this pass)

Added: this audit + improvement plan, threat model, getting-started, API index,
troubleshooting, GitHub community files, dependabot. Remaining: screenshots
(see `assets/screenshots/` if present), interactive HTML explainer (optional, not created).

## Recommended improvements

Prioritized in `IMPROVEMENT_PLAN.md`.

## Release blockers (for public source release)

1. **Owner license selection** — no LICENSE file exists; redistribution terms undecided.
2. First-commit secret re-scan after committing (history currently empty).
Non-blockers for source release (documented): live-provider verification, production
hardening — both are NO-GO gates for *operating* with real customer data, not for publishing source.
