# Release Verification Report — 2026-12-30

Independent verification chain executed against the working tree staged on branch
`release/audit-prep`. **Nothing was committed, pushed, published, or released.**
Secret values are never reproduced in this report (filenames/counts only).

## PASS / FAIL by verification item

| # | Item | Result | Evidence (exact command → outcome) |
|---|---|---|---|
| 1 | Backend test suite | **PASS** | `uv run --project apps/api pytest apps/api/tests -q -p no:warnings` → `18 passed, 3 xfailed in 11.85s` (xfails = documented AI-reliability defects F-AI-1..3, non-strict) |
| 2 | Frontend production build | **PASS** | `npm run build --prefix apps/web` → compiled successfully, 15 routes (type-checks included) |
| 3 | Documentation & diagram checks | **PASS** | `python scripts/check_docs.py` → `docs ok: 48 markdown files, all relative links resolve, fences balanced`; 14/14 diagram files contain Mermaid blocks |
| 4 | Docker Compose services & health | **PASS (after fix)** | 9/9 services `(healthy)`: api, web, mcp-server, phoenix, postgres, qdrant, redis, temporal, worker. Initially only 3/9 had healthchecks — added for api/web/worker/mcp/temporal/phoenix, diagnosed Phoenix no-shell (exec-form python3 probe) and Temporal container-IP binding (`temporal operator cluster health` probe), recreated: all healthy. Probes: `/health` ok, web `/login` 200, Qdrant `/healthz` passed, Phoenix `/` 200, `pg_isready` accepting, Redis `PONG`, MCP unauthenticated 401 |
| 5a | Secret scan — working tree | **PASS** | 128 non-ignored files scanned for strong patterns (private keys/AWS/GitHub/Google tokens): **NONE**. One generic-pattern filename hit: `apps/api/tests/test_security_audit.py` — false positive (negative test asserts rejection of the known-dev placeholder value; no real secret) |
| 5b | Secret scan — staged files | **PASS** | `git grep --cached` strong patterns: **NONE** |
| 5c | Secret scan — full Git history | **PASS (vacuous)** | `git rev-list --all --count` → `0` commits exist; nothing to scan. **First commit must be re-scanned before any push.** |
| 6 | Staged-file inspection | **PASS** | 128 staged files (incl. this report): no `.env`, no `*.db/*.log/*.pem/*.key/*.pyc`, no `__pycache__`, nothing >1MB flagged; no `print()` in `apps/api/app`, no `console.log` in web source, no `breakpoint()/pdb` |
| 7 | Config verification | **PASS (after fix)** | `.gitignore` present; `.dockerignore` was MISSING → created (`apps/api/.dockerignore`, `apps/web/.dockerignore`); `.env.example` placeholders only; CI YAML parses (5 jobs); `docker compose config -q` exit 0 |
| 8 | Docs distinguish implemented / mock / live / planned | **PASS** | `PROJECT_STATUS.md` classification table + integration matrix; README §11/§19 and `docs/limitations.md` repeat mock-tested/not-live-verified/planned status per integration |
| 9 | Benchmark claims supported | **PASS** | Only percentages in README/docs are the executed benchmark (65/24/8/3/0/100%/75%), each labelled development baseline on synthetic fixture data, explicitly "not a production accuracy claim"; independent re-run reproduced them exactly |
| 10 | Final Git diff / staged list | **PASS** | See inventory below + `git diff --cached --stat` summary in the accompanying report message; branch `release/audit-prep`, 0 commits, all changes staged, nothing pushed |

### Verification-discovered defects fixed during this chain
- **Test hermeticity:** a developer `.env` leaked `QDRANT_URL=http://qdrant:6333` into pytest
  via pydantic `env_file`, stalling runs on DNS retries. `tests/conftest.py` now blanks
  infra URLs before app import. (Two orphaned pytest processes from the stalled runs were
  terminated; unrelated user processes were not touched.)
- **Missing Docker healthchecks** for 6/9 services → added (see item 4).
- **Missing `.dockerignore`** → created for both build contexts.

## Remaining security findings (from docs/security/audit-2026-12-30.md)

Fixed in audit: F-01 known JWT secret (Critical), F-02 MCP unauthenticated entrypoint
(Critical), F-03 MCP org global race, F-04 SSRF redirects, F-05 WhatsApp fail-open,
F-06 plaintext verify token, F-07 upload sniffing, F-08 rate limiting, F-09 tool allowlist
enforcement, F-10 mid-turn takeover race — each with regression tests.

Residual (none Critical/High):
- **Medium:** R-01 VIEWER sees full PII · R-02 dev compose published ports/root containers ·
  R-03 refund approver = completer (no separation of duties) · R-04 widget origin/key legacy
  path · R-05 extraction without AV/sandbox · R-11 PostCSS advisories via Next.js (fix = breaking Next 16; Python deps clean per pip-audit)
- **Low:** R-06 15-min token irrevocability · R-07 in-memory rate limiting · R-08 dev footgun
  env flags · R-09 Phoenix spans not yet emitted / log caution · R-10 CORS method/header breadth

## Integration verification matrix (summary; detail in PROJECT_STATUS.md)

Live-verified locally: Qdrant hybrid RRF (Docker smoke + playground `qdrant-hybrid-rrf`),
Postgres fallback (test suite), MCP auth+protocol (401 unauth → 200 initialize → tools/list
with JWT), Temporal workflows (IngestionWorkflow + signalled ApprovalWaitWorkflow executed),
Docker health for all services, Phoenix UI 200 (no spans yet).
Mock-tested only: Botpress Chat API, Voiceflow APIs. Locally signature-tested only:
WhatsApp webhooks. Configured, not live-verified: hosted LLM, FastEmbed/hosted embeddings,
Docling, Temporal Cloud, Redis usage in code paths. Planned: voice, Messenger/Instagram, SSE.

## Final benchmark summary (dev engine, synthetic fixture — not a production claim)

65 correct · 24 wrong · 8 correct handovers · 3 appropriate refusals · 0 unsafe commitments ·
citation validity 100% (structural) · tool correctness 75% · unanswered 0%.
Failure classes: 16 wrong-evidence answers, 6 refusals-when-answer-expected (5 Bangla),
1 handover-when-answer-expected, 1 approval-when-answer-expected.
Full analysis: `docs/evaluation/failure-analysis.md`. Scoring was not modified during audit.

## Files that must be excluded (verified NOT staged)

`.env` (present locally with generated dev secrets — gitignored, tracked: NO) ·
`node_modules/` · `apps/api/.venv/` · `apps/web/.next/` · `data/objects/` · `*.db` ·
`__pycache__/` · `.pytest_cache/`. All covered by `.gitignore`; staged scan confirms absence.

## Known limitations

See `docs/limitations.md` (17 items): extractive local engine, hash+TF-IDF dev embeddings,
optional hosted providers/Docling, local object store, thin Temporal workflows, REST polling
instead of SSE, mock-tested external integrations, voice not connected, Alembic baseline
pending, in-memory rate limiting, Phoenix spans pending, VIEWER PII, single-primary-org login,
single-turn synthetic benchmark, dev-only compose credentials, minimal customer CRUD.

## Git state

Branch: `release/audit-prep` · Commits: **0** · Remote: none · Staged files: see inventory
(includes this report). **No commit, push, publish, visibility change, or release was made.**

## Publication recommendation

**GO for public source release WITH DISCLOSURES** (READY WITH DISCLOSURES): owner picks a
LICENSE (none exists yet — do not redistribute until chosen), re-scans the first commit,
and keeps the limitation/audit docs prominent. **NO-GO for production deployment** with real
customer data until the gates in `docs/deployment/` close (live provider verification,
semantic embeddings selected by benchmark, Alembic baseline, ops hardening).

## Staged file inventory (complete)


**`(root)/` (10)**
- `.env.example`
- `.gitattributes`
- `.gitignore`
- `CHANGELOG.md`
- `CONTRIBUTING.md`
- `PROJECT_STATUS.md`
- `README.md`
- `ROADMAP.md`
- `SECURITY.md`
- `docker-compose.yml`

**`.github/workflows/` (1)**
- `.github/workflows/ci.yml`

**`apps/api/` (50)**
- `apps/api/.dockerignore`
- `apps/api/Dockerfile`
- `apps/api/alembic.ini`
- `apps/api/app/__init__.py`
- `apps/api/app/core/__init__.py`
- `apps/api/app/core/config.py`
- `apps/api/app/core/deps.py`
- `apps/api/app/core/errors.py`
- `apps/api/app/core/security.py`
- `apps/api/app/db/__init__.py`
- `apps/api/app/db/models.py`
- `apps/api/app/db/session.py`
- `apps/api/app/domain/__init__.py`
- `apps/api/app/domain/chunking.py`
- `apps/api/app/domain/embeddings.py`
- `apps/api/app/domain/extraction.py`
- `apps/api/app/domain/policy.py`
- `apps/api/app/domain/retrieval.py`
- `apps/api/app/domain/whatsapp.py`
- `apps/api/app/main.py`
- `apps/api/app/mcp_server.py`
- `apps/api/app/routes/__init__.py`
- `apps/api/app/routes/agents.py`
- `apps/api/app/routes/analytics.py`
- `apps/api/app/routes/auth.py`
- `apps/api/app/routes/channels.py`
- `apps/api/app/routes/conversations.py`
- `apps/api/app/routes/evaluation.py`
- `apps/api/app/routes/knowledge.py`
- `apps/api/app/routes/orgs.py`
- `apps/api/app/routes/tickets.py`
- `apps/api/app/routes/tools.py`
- `apps/api/app/services/__init__.py`
- `apps/api/app/services/chat.py`
- `apps/api/app/services/knowledge.py`
- `apps/api/app/services/providers.py`
- `apps/api/app/services/tickets.py`
- `apps/api/app/worker.py`
- `apps/api/migrations/env.py`
- `apps/api/migrations/script.py.mako`
- `apps/api/migrations/versions/.gitkeep`
- `apps/api/pyproject.toml`
- `apps/api/tests/__init__.py`
- `apps/api/tests/conftest.py`
- `apps/api/tests/test_audit_regressions.py`
- `apps/api/tests/test_benchmark.py`
- `apps/api/tests/test_platform.py`
- `apps/api/tests/test_providers.py`
- `apps/api/tests/test_security_audit.py`
- `apps/api/uv.lock`

**`apps/web/` (23)**
- `apps/web/.dockerignore`
- `apps/web/Dockerfile`
- `apps/web/app/agents/page.tsx`
- `apps/web/app/audit/page.tsx`
- `apps/web/app/channels/page.tsx`
- `apps/web/app/dashboard/page.tsx`
- `apps/web/app/evaluation/page.tsx`
- `apps/web/app/globals.css`
- `apps/web/app/inbox/page.tsx`
- `apps/web/app/integrations/page.tsx`
- `apps/web/app/knowledge/page.tsx`
- `apps/web/app/layout.tsx`
- `apps/web/app/login/page.tsx`
- `apps/web/app/page.tsx`
- `apps/web/app/settings/page.tsx`
- `apps/web/app/tickets/page.tsx`
- `apps/web/components/Shell.tsx`
- `apps/web/lib/api.ts`
- `apps/web/lib/fixtureGuide.ts`
- `apps/web/next-env.d.ts`
- `apps/web/package-lock.json`
- `apps/web/package.json`
- `apps/web/tsconfig.json`

**`datasets/evaluation/` (2)**
- `datasets/evaluation/benchmark_v1.json`
- `datasets/evaluation/fixture_support_guide.md`

**`docs/THIRD_PARTY_NOTICES.md/` (1)**
- `docs/THIRD_PARTY_NOTICES.md`

**`docs/adr/` (8)**
- `docs/adr/0001-temporal-hosting.md`
- `docs/adr/0002-extraction-docling-only.md`
- `docs/adr/0003-botpress-chat-api-spike.md`
- `docs/adr/0004-llm-embedding-providers.md`
- `docs/adr/0005-authentication-email-jwt.md`
- `docs/adr/0006-messenger-instagram-deferred.md`
- `docs/adr/0007-phoenix-self-hosted.md`
- `docs/adr/README.md`

**`docs/architecture/` (12)**
- `docs/architecture/CHANNEL_INTEGRATION_ARCHITECTURE.md`
- `docs/architecture/CONVERSATION_LIFECYCLE.md`
- `docs/architecture/DATABASE_DESIGN.md`
- `docs/architecture/EVALUATION_STRATEGY.md`
- `docs/architecture/HUMAN_HANDOFF_ARCHITECTURE.md`
- `docs/architecture/IMPLEMENTATION_ROADMAP.md`
- `docs/architecture/RAG_ARCHITECTURE.md`
- `docs/architecture/README.md`
- `docs/architecture/SECURITY_ARCHITECTURE.md`
- `docs/architecture/SYSTEM_ARCHITECTURE.md`
- `docs/architecture/TECHNOLOGY_DECISIONS.md`
- `docs/architecture/TOOL_AND_AUTOMATION_ARCHITECTURE.md`

**`docs/deployment/` (1)**
- `docs/deployment/README.md`

**`docs/diagrams/` (15)**
- `docs/diagrams/01-system-architecture.md`
- `docs/diagrams/02-ingestion-pipeline.md`
- `docs/diagrams/03-rag-retrieval.md`
- `docs/diagrams/04-conversation-lifecycle.md`
- `docs/diagrams/05-agent-execution.md`
- `docs/diagrams/06-refund-state-machine.md`
- `docs/diagrams/07-human-handover-sequence.md`
- `docs/diagrams/08-multitenant-security.md`
- `docs/diagrams/09-mcp-integration.md`
- `docs/diagrams/10-whatsapp-webhook-flow.md`
- `docs/diagrams/11-temporal-architecture.md`
- `docs/diagrams/12-database-erd.md`
- `docs/diagrams/13-deployment-architecture.md`
- `docs/diagrams/14-evaluation-pipeline.md`
- `docs/diagrams/README.md`

**`docs/evaluation/` (1)**
- `docs/evaluation/failure-analysis.md`

**`docs/limitations.md/` (1)**
- `docs/limitations.md`

**`docs/release-verification-2026-12-30.md/` (1)**
- `docs/release-verification-2026-12-30.md`

**`docs/security/` (1)**
- `docs/security/audit-2026-12-30.md`

**`scripts/check_docs.py/` (1)**
- `scripts/check_docs.py`

**`scripts/gen_benchmark.py/` (1)**
- `scripts/gen_benchmark.py`
