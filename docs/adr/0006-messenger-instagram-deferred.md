# ADR-0006 — Messenger & Instagram Deferred Pending Eligibility (D6)

Status: **Accepted** · 2026-12-30 · Owner-approved

## Context
Facebook Messenger and Instagram messaging sit behind Meta app review and, for Instagram,
messaging-access eligibility that must be verified per business/app. Timelines cannot be
promised before that verification.

## Decision
- Messenger/Instagram are **deferred** from the committed roadmap. They enter only via an
  eligibility spike (Phase 11+) that verifies: app-review requirements, IG messaging
  permission eligibility for target business types, webhook/Graph API shapes, and pricing.
- Until then the capability matrix (CHANNEL doc §5.6) marks them unsupported, and the
  ChannelPort design keeps multi-day adapter work possible without core changes.

## Consequences
- No dates are committed to customers/prospects for these channels.
- The spike is time-boxed and ends in go/no-go with a superseding ADR if adopted.
