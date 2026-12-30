# 8. Security Architecture

Status: **D1–D7 approved 2026-12-30** · v1.0 (D5 email+JWT ADR-0005 with Phase-3 validation; policy/auditability §8.9) · Threat model v1 (review each phase) · pending final architecture review

## 8.1 Assets & adversaries

Assets: tenant conversations/documents (isolation is the product), channel tokens
(WhatsApp/Botpress/Voiceflow), LLM API keys, customer PII, tool credentials to tenant
systems, audit integrity. Adversaries: cross-tenant attackers, prompt-injection via
customer messages *and* uploaded documents, webhook spoofers, credential stuffers,
malicious/compromised tenant integrations, insider misuse (agent snooping across orgs).

## 8.2 Authentication

- **Admin/agent users (D5 approved, ADR-0005):** email+password (Argon2id) → short-lived
  JWT access (15 min) + rotating refresh tokens (httpOnly Secure cookie, reuse detection,
  family revocation on reuse) — validated in the Phase 3 spike, including the MCP
  resource-server metadata flow. All downstream code consumes only a verified
  `Principal {user_id, organization_id, roles, scopes, auth_assurance}` behind internal
  interfaces, so an external IdP / SSO / MFA can replace issuance later without touching
  authorization logic. TOTP MFA for OWNER/ADMIN is the first planned add-on (additive, per
  the same public interfaces). `auth_assurance` feeds the Business Policy Engine's step-up
  requirements (TOOL §6.3) — anonymous widget < channel-verified < verified < MFA-verified.
- **End customers (web):** widget session token (signed, org+agent+customer scoped,
  expiry) → upgraded to a customer session on OTP/email-link verification. WhatsApp/
  Telegram/etc: identity asserted by the verified channel (signature-validated webhook) —
  treated as *channel-verified*, a lower assurance than password login; HIGH_IMPACT actions
  require step-up verification per §TOOL §6.3.
- **Service-to-service:** Botpress/Voiceflow/MCP callers present scoped bearer tokens we
  issue (audience-bound, short-lived where the provider allows), never admin credentials.

## 8.3 Authorization (RBAC + scopes)

Roles OWNER > ADMIN > SUPPORT_MANAGER > SUPPORT_AGENT > VIEWER (per membership), enforced
in FastAPI dependencies at the route/service boundary. VIEWER is read-only *and* PII-masked
(see §8.5). Tool scopes (§TOOL §6.2) are a separate axis from human RBAC: an agent-version's
toolset ∩ conversation principal's scopes. Break-glass: OWNER-only, time-boxed, fully audited.

## 8.4 Tenant isolation (the load-bearing control)

1. Org id **always** from the authenticated principal/token claims, never request bodies.
2. Repository layer: single `TenantSession` wrapper that injects org predicates; raw
   `select()` outside repositories is lint-forbidden in modules.
3. Qdrant filters built server-side (§RAG §4.6); IDs from the LLM are validated against the
   retrieved set before use (citations, tools).
4. Postgres RLS as Phase-3 defence-in-depth (§DATABASE §2.1) with per-transaction
   `SET LOCAL` — adopted only with isolation tests proving no pool leakage.
5. **Isolation test suite is a merge gate:** cross-org matrix over every resource type
   (read/update/delete/export), run against a real DB in CI. A failing isolation test
   blocks release, no exceptions.

## 8.5 Secrets & encryption

- Static: Postgres disk encryption (infra) + column-level envelope encryption for
  `credentials_enc` (WhatsApp tokens, Botpress/Voiceflow PATs, tenant API keys, HIGH_IMPACT
  tool args). AES-256-GCM via a KMS-backed key in prod (cloud KMS or Vault); locally a
  key from env (dev only, loudly warned). Key rotation = re-encrypt job, versioned ciphertext.
- In transit: TLS everywhere; HSTS at edge. Webhook payloads stored in S3 private bucket,
  presigned URLs only (≤15 min) for agent UI media.
- Logs: structured JSON with a redaction filter (tokens, emails, phone numbers, card-like
  patterns → masked, preserving job correlation). Errors returned to clients are typed
  envelopes; stack traces are server-log only. Phoenix traces: **no raw PII by default** —
  span attributes carry ids/hashes/scores; conversation text only behind an explicit org
  opt-in with retention limits (Phoenix also ships PII-detection evaluators we run sampled).

## 8.6 Webhook & integration security

- Per-provider verification: WhatsApp HMAC-SHA256 over raw body (app secret) + GET verify
  token; Telegram secret-token header; Botpress/Voiceflow per their docs (shared secret
  header/HMAC where offered) — each adapter implements its provider's documented scheme,
  tested with spoofed-signature cases.
- Replay: provider event ids deduped (§CHANNEL §5.3); timestamps/skew checked where the
  provider includes them. All webhook failures are **loud**: stored, metered, alerted —
  never silent 200-and-drop.

## 8.7 Prompt injection & untrusted content

Retrieved documents, customer messages, web fetches, and tool outputs are **data, never
instructions**: delimited framing + explicit instruction hierarchy in prompts; tool
allowlisting per run (§TOOL §6.2); output validation (§4.7 RAG); HIGH_IMPACT approval gate
is server-side and cannot be prompt-talked away; fetched URLs go through SSRF guards and
their text cannot carry tool authority. Targeted eval suite of injection cases (EVALUATION §6)
is part of regression — treated as security tests, not quality suggestions.

## 8.8 Input, upload & abuse controls

- API: Pydantic v2 strict schemas at boundaries; rate limits per org/principal/endpoint
  (Redis, with DB-independent degradation); request size caps; widget origin allowlist
  per agent (CORS is configured, not `*`).
- Uploads: extension+MIME sniffing, size caps (per org), AV scan hook (ClamAV-class in
  compose; mandatory in prod), extraction in sandboxed worker (no network egress for the
  extractor activity), zip-bomb decompression limits.
- LLM abuse/cost: per-org token/conversation budgets with hard stops, per-conversation
  turn caps, bot/CAPTCHA readiness for public widget (provider decision at launch).
- Self-harm/illegal-content handling: classifier → immediate human escalation path +
  org-configurable safety response; never argued with by the model (§HANDOFF §7.2.6).

## 8.9 Audit & forensics

Append-only `audit_events` (§DATABASE) written in the same transaction as the change
where feasible; hash-chained optional (Phase-3 decision — cost/benefit). Admin actions,
approvals, exports, secret access, merges, and role changes are always audited.
**Trust auditability (mandatory):** for every consequential turn the audit trail must be
able to reconstruct — customer request, AI response, retrieved sources (citations),
confidence/evaluation signals, tool calls with verified results, policy decisions
(`policy_evaluations` reason codes), approval status, human interventions, and the final
action result — with sensitive fields redacted/encrypted per §8.5 and retention per
§DATABASE §2.7. If any link is missing, the action is treated as unauditable and the
customer-facing confirmation must not have been sent (design invariant, tested in Phase 6).
Exports (conversations/documents) require ADMIN+, are watermarked with exporter+time,
and are themselves audited (data-exfiltration tripwire).

## 8.10 Privacy lifecycle

Data-minimisation defaults, per-org retention (§DATABASE §2.7), GDPR erase/anonymise job,
region pinning via config (single-region v1; multi-region is infra, not app, work).
Sub-processor reality is documented for tenants: LLM/embedding providers receive prompt
content — orgs choose models, and local/Ollama-class providers exist for no-egress
deployments. We never train on tenant data.

## 8.11 OWASP-style checklist (Phase 14 gate)

Auth/session, broken access control (isolation suite), injection (SQL via ORM params;
prompt-injection suite), SSRF (URL ingest), XXE/zip (parsers), insecure deserialisation
(Temporal/Pydantic boundaries), security headers/CSP for web, dependency pinning + `uv`
lockfiles + image scanning in CI.
