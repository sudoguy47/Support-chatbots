# ADR-0003 — Botpress: Chat API Proxy Spike First (D3)

Status: **Accepted** · 2026-12-30 · Owner-approved

## Context
Botpress offers (a) a Chat API scoped to its *Chat integration* only, and (b) a Runtime API
that reaches full fidelity only via a custom integration built in TypeScript and deployed
into Botpress. Pricing (verified 2026-12-30, ⚠️ re-verify at purchase): per-conversation
since May 2026 — Free 100 conv/mo, Plus $150/mo (250 incl.), Team $750/mo (1,500 incl.).

## Decision
- Phase 9 starts with a **spike** of the Chat API proxy behind our `AgentEnginePort`:
  our DB stays canonical, Botpress conversation/user ids live in `external_ref`, and every
  Botpress-initiated conversation is metered in `usage_events`.
- A deeper custom Botpress integration is built **only if** the spike demonstrably fails
  stated requirements (streaming, events, takeover semantics), with its own estimate
  approved at that gate. It is not assumed in the base plan.
- Botpress may never hold tenant system credentials directly; tool calls go to our
  authenticated endpoints (scoped tokens, approval gate applies).

## Consequences
- Cheapest path to a working Botpress engine; capability gaps surface as explicit
  `UnsupportedOperation` fallbacks (CHANNEL doc §5.6), not silent wrong behaviour.
- Known limitation accepted for Chat-API mode: Botpress-side sends cannot be mediated
  per-message by our control state — HUMAN-controlled conversations on Botpress engines
  are flagged in UI until/unless the custom integration closes this.
