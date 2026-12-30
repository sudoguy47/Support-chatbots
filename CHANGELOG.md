# Changelog

All notable changes are recorded here. Dates are UTC. This project has not had a public
release yet; entries below describe the pre-release hardening pass.

## [Unreleased] — Release-audit hardening, 2026-12-30

### Security fixes (audit F-01…F-10, see docs/security/audit-2026-12-30.md)
- JWT secret fail-fast outside dev/test; compose requires `JWT_SECRET` (F-01).
- MCP server now serves the authenticated app via uvicorn (previously bypassed JWT
  middleware); org carried in a per-request ContextVar; SDK app-factory compatibility (F-02/F-03).
- SSRF guard re-validates every redirect hop (F-04).
- WhatsApp webhooks fail closed when no app secret is configured (F-05); verify tokens
  moved into encrypted credentials (F-06).
- Upload extension allowlist + executable sniffing (F-07).
- In-memory rate limiting for auth/widget-token endpoints (F-08).
- Agent tool allowlist actually enforced in the chat engine (F-09).
- Mid-turn human-takeover re-check before AI send; drafts discarded to internal notes (F-10).

### Added
- 14 Mermaid architecture diagrams (`docs/diagrams/`).
- Independent security audit + benchmark failure analysis (`docs/security/`, `docs/evaluation/`).
- Audit regression tests: 7 security tests + 3 xfail AI-reliability tests.
- GitHub Actions CI (backend tests, frontend build, docs validation, dependency audits).
- Release documentation set: README (24 sections), CONTRIBUTING, SECURITY, ROADMAP,
  PROJECT_STATUS, limitations, deployment guide, third-party notices.

### Verified (not changed)
- Benchmark re-run reproduces reported baseline exactly (65/24/8/3/0/100%/75%) with the
  local dev engine on synthetic fixture data — see failure analysis for the 24 breakdown.

## [0.1.0] — Initial implementation (pre-audit)

- FastAPI modular monolith + Next.js UI; Postgres/Qdrant/Redis/Temporal/Phoenix compose stack.
- Custom RAG (hybrid RRF, citations), Business Policy Engine, refund state machine,
  human handover, tickets, agent builder with immutable versions.
- WhatsApp Cloud API adapter, Botpress/Voiceflow adapters, MCP server.
- 100-question evaluation benchmark and lab.
