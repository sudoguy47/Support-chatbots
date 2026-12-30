# Troubleshooting

## Docker won't start: "port is already allocated"
Host ports 5432/6333/6379 are commonly taken by local services. Compose maps Postgres to
**15432**, Qdrant to **16333**, Redis to **16379** — if you changed them back, expect clashes.
Check with `docker compose ps` and `netstat -ano | findstr :5432` (Windows).

## Compose fails fast on JWT_SECRET
`JWT_SECRET: ${JWT_SECRET:?…}` is intentional (audit F-01). Copy `.env.example` to `.env`
and set a long random value; also set `SECRETS_ENCRYPTION_KEY` for production mode.

## Tests hang or crawl when a repo-root `.env` exists
Pydantic loads `.env` (relative to cwd), so `QDRANT_URL=http://qdrant:6333` from your dev
`.env` leaks into pytest and stalls on DNS retries. `tests/conftest.py` blanks infra URLs —
if you fork the tests, keep that isolation. Symptom: pytest sits for minutes with high CPU.

## MCP returns 401 / 406
401 without a correct `Accept: application/json, text/event-stream` + Bearer JWT is expected.
406 means the Accept header is missing a required type. `MCP_AUTH_DISABLED=1` is a local-dev
escape hatch only — never in production.

## Temporal healthcheck "unhealthy" but worker connects
Temporal binds its **container IP**, not loopback. The compose healthcheck therefore uses
`temporal operator cluster health --address temporal:7233` (service DNS), not 127.0.0.1.
Fresh volumes need ~1–2 minutes of DB schema setup (`start_period: 60s`).

## Phoenix container has no shell
Its image is minimal: healthchecks must use exec form (`python3 -c …`), not `CMD-SHELL`.

## WhatsApp webhook returns 503
Fail-closed by design: no app secret is configured (env `WHATSAPP_APP_SECRET` or per-account
encrypted credentials). Configure it, or webhooks are rejected and recorded as FAILED events.

## Bangla answers refuse or miss
Expected with dev hash/TF-IDF embeddings (lexical only). Use the FastEmbed multilingual
extra or a hosted provider, then re-run the benchmark — see failure analysis (F-AI-3/H-1).

## Old tokens stop working after changing JWT_SECRET
Expected: all JWTs are signed with the current secret. Users must log in again; refresh
tokens are also invalidated in practice because access rotation needs a valid session.

## Qdrant playground says `postgres-fallback`
Qdrant is unreachable or empty from the API container. Check `QDRANT_URL`, container DNS,
and `qdrant_indexed` in document metadata. The fallback is announced in the trace, never silent.
