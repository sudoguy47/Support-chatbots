# Deployment Guide

## Local / demo (verified)

```bash
cp .env.example .env        # set JWT_SECRET (>=32 random chars) + SECRETS_ENCRYPTION_KEY
docker compose up -d        # api :8000 · web :3000 · postgres :15432 · qdrant :16333
                            # redis :16379 · temporal :7233 · mcp :8001
docker compose --profile observability up -d phoenix   # http://localhost:6006
```

Host ports 15432/16333/16379 avoid clashes with common local services; container-internal
URLs (service names, standard ports) are unaffected. The dev database password in compose
(`support`) and bind-mounted app code are **local-only conveniences**.

## Production checklist (not yet satisfied — gates for operating with real data)

- [ ] `ENVIRONMENT=production` with strong `JWT_SECRET` + `SECRETS_ENCRYPTION_KEY`
      (the API refuses to boot otherwise — audit F-01).
- [ ] Alembic: generate the initial revision, set `AUTO_CREATE_TABLES=false`, deploy with
      `alembic upgrade head`; rehearse a restore.
- [ ] Data services internal-only (no host-published Postgres/Qdrant/Redis ports);
      managed Postgres/Qdrant or HA clusters; backups + restore drill.
- [ ] Temporal: Cloud or HA self-hosted per ADR-0001 (measure action volume first).
- [ ] Object storage: S3-compatible endpoint; lifecycle/retention per org policy.
- [ ] Edge: TLS termination, Redis-backed rate limiting (v1 limiter is in-memory),
      tightened CORS origins/methods.
- [ ] Live provider verification: WhatsApp Meta app + test number, Botpress/Voiceflow
      workspaces, hosted LLM/embeddings chosen by benchmark (ADR-0004).
- [ ] Secrets via environment/secret manager only; rotate anything that ever appeared
      in logs/tickets; `MCP_AUTH_DISABLED` must remain unset.
- [ ] Containers: non-root users, pinned digests, image/vulnerability scanning in CI.
- [ ] Phoenix: enable OTLP instrumentation (code pending) with PII-safe attributes,
      or disable `PHOENIX_ENDPOINT`.

## Configuration reference

All variables are documented in [`.env.example`](../../.env.example). Compose fails fast
when `JWT_SECRET` is unset. Per-tenant channel/provider credentials are stored encrypted
in the database (set via UI/API), never in env files, in production deployments.
