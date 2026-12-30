# Security Policy

## Reporting a vulnerability

Please report suspected vulnerabilities **privately to the repository owner** (open a
private security advisory once the repository is public, or contact the maintainer
directly) — do not open a public issue with exploit details, tokens, or customer data.
Include: affected component, reproduction steps, impact, and any logs with secrets removed.
You can expect an acknowledgement within a few business days; critical issues are triaged first.

## Supported scope

Pre-release software: fixes land on the main development branch. There is no supported
release train yet, and no SLA. Treat every deployment as pre-production until the
verification items in `PROJECT_STATUS.md` (live provider checks, semantic embeddings,
production hardening) are closed by the owner.

## Deployment security requirements (minimum)

- Set `JWT_SECRET` (≥32 random chars) and `SECRETS_ENCRYPTION_KEY` — production mode
  (`ENVIRONMENT=production`) refuses to boot without them.
- Never commit a filled `.env`; rotate any credential that ever touched a log or ticket.
- Keep `MCP_AUTH_DISABLED` unset; keep database/vector ports off public networks;
  put TLS in front of web/API; move rate limiting to Redis/edge (v1 limiter is in-memory).
- Configure WhatsApp `app_secret` per channel account — webhooks fail closed without it.

## Known residual risks

See `docs/security/audit-2026-12-30.md` (R-01…R-10) and `docs/limitations.md`.
Highlights: VIEWER PII masking pending, refund approver/completer separation-of-duties
pending, extraction runs without AV sandboxing, containers run as root in dev compose.
