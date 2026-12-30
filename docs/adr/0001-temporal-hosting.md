# ADR-0001 — Temporal Hosting (D1)

Status: **Accepted** · 2026-12-30 · Owner-approved

## Context
Temporal is used for durable, human/time-waiting work only (ingestion, SLA watches,
tool-approval waits, conversation entity timers, evaluation runs). Cloud pricing verified
2026-12-30: Developer tier from $0 + ~$50/M actions + storage/support %; Business ≥ $500/mo.
Self-hosted is licence-free but requires operating the Temporal service + its database.

## Decision
- **Development/demo:** self-hosted Temporal server in `docker-compose.yml`.
- **Production:** architecture stays Cloud-compatible (same Python SDK, namespaces as
  config, no self-host-only features); Cloud vs self-hosted cluster is a deployment
  decision revisited with measured action volume.

## Consequences
- Local dev has zero vendor cost/account friction; `docker compose up` stays the repro test.
- No workflow may use self-hosted-only behaviours (e.g. unlimited retention assumptions).
- Track action volume from first deployment (`usage_events`-adjacent metrics) so the
  production hosting decision is costed with data, not guesses.
- Revisit trigger: production go-live, or measured actions making Cloud materially
  cheaper than operating self-hosted HA.
