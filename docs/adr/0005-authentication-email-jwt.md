# ADR-0005 — Authentication: Email + JWT First, IdP-Extensible (D5)

Status: **Accepted** · 2026-12-30 · Owner-approved · **Validate during Phase 3**

## Context
V1 needs admin/agent auth with org memberships/roles, rotating sessions, and a clean seam
for external IdP/SSO/MFA later. The MCP server must act as an OAuth 2.1 **resource server**
(spec 2026-07-28), i.e. validate tokens from an issuer rather than issue them itself.

## Decision
- Phase 3 builds: email + Argon2id password, short-lived JWT access tokens (15 min),
  rotating refresh tokens (httpOnly cookie, reuse detection), role checks via FastAPI
  dependencies derived from `memberships`.
- The auth module sits behind internal interfaces (`Principal`, token validation) so an
  external OIDC IdP (SSO/SAML, MFA/TOTP) can replace issuance without touching
  authorization logic: downstream code only ever consumes a verified `Principal`
  {user_id, organization_id, roles, scopes, auth_assurance}.
- `auth_assurance` (password / verified-channel / OTP / MFA) is carried on the principal
  and consumed by the Business Policy Engine for step-up verification on HIGH-risk actions.
- Phase 3 exit includes a validation spike: confirm token lifetimes, refresh rotation,
  and the MCP resource-server metadata flow work against this issuer design; if an
  external IdP proves cheaper at that point, record a superseding ADR before Phase 11.

## Consequences
- No vendor dependency to start; SSO/MFA remain addable per-tenant later.
- JWT pitfalls are designed-in mitigations: rotation + reuse detection, audience/scope
  binding, revocation list for access tokens on role removal (short TTL bounds exposure).
- End-customer assurance stays channel-derived and lower than password login — HIGH-risk
  actions require step-up regardless of channel.
