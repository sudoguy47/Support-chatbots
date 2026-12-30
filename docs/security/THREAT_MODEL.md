# Threat Model (v1, 2026-12-30)

Scope: this platform as deployed from `docker-compose.yml`. Companion:
`audit-2026-12-30.md` (findings F-01…F-10 fixed, R-01…R-11 residual).

## Assets
Tenant conversations/documents (isolation is the product) · channel & integration
credentials · LLM/embedding API keys · customer PII · refund/payment state ·
audit/policy history integrity · evaluation integrity (benchmark must not be gameable).

## Actors
Unauthenticated internet attacker · malicious end-customer · malicious/compromised
tenant admin or agent · prompt-injection via uploaded documents/customer messages ·
spoofed webhooks · compromised MCP/Botpress/Voiceflow client credentials · insider snooping.

## Trust boundaries
1. **Browser/widget → API**: JWT (user) or widget token (anonymous, scoped org+agent).
2. **Meta/providers → webhooks**: HMAC/secret verification, fail-closed.
3. **API → Qdrant**: server-built org/KB filters; LLM never supplies filters.
4. **LLM/context → tools**: retrieved text and tool outputs are untrusted data;
   only registry tools execute, only through the Policy Engine.
5. **MCP clients → MCP server**: bearer JWTs; org from claims via ContextVar.
6. **Worker → object store/DB**: same-org job payloads; extraction is untrusted-input code.

## Key threats & mitigations (implemented unless marked residual)

| Threat | Mitigation | Residual |
|---|---|---|
| Cross-tenant data read (API or vector) | Org predicates from token claims everywhere; server-built Qdrant filters; hydration re-check; 404-not-403 probing resistance; isolation tests | RLS defense-in-depth planned |
| Prompt injection (doc/message → tool misuse) | Untrusted-data framing; tool allowlist ∩ scopes; customer binding forced; HIGH-risk human approval; output commitment guardrail | Bait-paraphrase intent gap (H-3) |
| Unauthorized financial commitment | Refund state machine; verified-result rule; approval workflow; template variable guardrail | SoD missing (R-03) |
| Webhook spoofing/replay | HMAC over raw body, constant-time compare, fail-closed, wamid dedup, loud recording | — |
| Credential stuffing / token theft | Argon2id, short JWT TTL, rotating hashed refresh tokens with reuse revocation, rate limiting (in-memory) | Redis limiter (R-07), token denylist (R-06) |
| SSRF via URL ingestion | Scheme/host guard re-applied per redirect hop, private/loopback/link-local rejection, size/time caps | DNS-rebinding TOCTOU remains theoretically; egress proxy in prod |
| Malicious uploads | Extension allowlist + MZ/ELF sniff, size cap | No AV/sandbox yet (R-05) |
| Insider snooping across orgs | Membership checks per request; audit events; VIEWER still sees PII (R-01) | Masking planned |
| Evaluation gaming | Frozen versioned dataset; single-label outcomes; deterministic scoring; safety gate = 0 commitments | Sentence-level citation precision unmeasured |
| MCP credential misuse | JWT resource-server checks; org from claims; audited writes; HIGH-risk still approval-gated | `MCP_AUTH_DISABLED` dev footgun (R-08) |

## Assumptions & out of scope
TLS terminates at a trusted edge (not in compose); DB/vector ports are internal in real
deployments; provider-side security (Meta/Botpress/Voiceflow accounts) is the customer's
responsibility; model providers receive prompt content (tenants choose providers, local
options exist). Production deployment gates: `docs/deployment/README.md`.
