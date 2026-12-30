# Getting Started

Prerequisites: Docker + Compose (recommended), or Python ≥3.12 with `uv` and Node ≥22.

## Docker (full stack)

```bash
cp .env.example .env
# Set JWT_SECRET (compose fails fast without it) and SECRETS_ENCRYPTION_KEY:
#   python -c "import secrets; print(secrets.token_urlsafe(48))"
docker compose up -d
docker compose --profile observability up -d phoenix   # optional, http://localhost:6006
```

Web: http://localhost:3000 · API: http://localhost:8000/health (OpenAPI at `/docs`).
Create your organization on the login page, then follow the 5-minute demo in the root
README (§9.3): seed the fixture guide, create + publish an agent, chat in Inbox,
try a refund demand (approval queue), and run the benchmark in Evaluation.

Host ports (Postgres 15432, Qdrant 16333, Redis 16379) avoid clashes with common local
services; container URLs are unaffected.

## Local development (no Docker)

```bash
cd apps/api && uv sync --group dev && uv run uvicorn app.main:app --reload --port 8000
cd ../web && npm install && npm run dev
uv run pytest tests -q        # from apps/api
```

Local mode uses SQLite + the Postgres-fallback retriever (announced in traces);
Qdrant/Temporal/Redis are optional locally. Set `QDRANT_URL` to enable hybrid search.

## First knowledge base + agent (API sketch)

1. `POST /auth/register` → tokens. 2. `POST /knowledge/bases`.
3. `POST /knowledge/bases/{id}/documents/text` (or `/upload`, `/url`).
4. `POST /agents` → `POST /agents/{id}/versions` (KB ids, tone, languages) → `POST /agents/{id}/publish`
   (returns the one-time widget key).
5. Chat via `POST /widget/token` + `/widget/conversations`, or the authenticated
   `POST /conversations/{id}/messages` used by the Inbox test panel.

## Where things live

Architecture: `docs/architecture/` · Diagrams: `docs/diagrams/` · Audit: `docs/audit/` ·
Security: `docs/security/` · Evaluation: `docs/evaluation/` · Deployment: `docs/deployment/`.
