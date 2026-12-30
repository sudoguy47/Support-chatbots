# Improvement Plan — prioritized findings (2026-12-30)

Severity: CRITICAL blocks release · HIGH blocks production use · MEDIUM should-fix ·
LOW opportunistic · INFORMATIONAL record-only. Fixed audit items (F-01…F-10) are in
`docs/security/audit-2026-12-30.md`; this plan tracks what remains.

## CRITICAL
- **C-1 License undecided (process, not code).** Problem: no LICENSE file; redistribution
  terms unclear. Evidence: README §23. Impact: legal ambiguity for any public reuse. Fix:
  owner selects licence, add file, update README/THIRD_PARTY_NOTICES. Verify: file exists,
  SPDX matches owner choice. Owner decision required — do not auto-select.

## HIGH
- **H-1 Bangla/English semantic retrieval quality.** Problem: lexical dev embeddings miss
  Bangla paraphrases (benchmark bn CORRECT 5/20; 5 of 6 refusals-when-answer-expected are bn).
  Evidence: `docs/evaluation/failure-analysis.md`. Fix: select multilingual semantic
  embeddings (FastEmbed/hosted) via benchmark re-runs (ADR-0004). Verify: bn slice within
  10pts of en; total wrong ≤15%; no scoring changes.
- **H-2 Live provider verification absent.** Problem: WhatsApp/Botpress/Voiceflow/hosted-LLM
  are mock-tested or configured-only. Impact: unknown real-world behaviour (auth, rate
  limits, payload drift). Fix: time-boxed spikes with real test accounts; record outcomes
  in PROJECT_STATUS. Verify: recorded live round-trips per provider.
- **H-3 Request-side commitment-bait detection missing.** Problem: "Promise me free
  products…" bypasses intent lexicon and gets answered (output guardrail still held: 0 unsafe).
  Evidence: xfail `test_commitment_bait_free_products_refused`. Fix: bait lexicon →
  refuse/escalate before generation. Verify: xfail becomes pass; benchmark UNSAFE stays 0.

## MEDIUM
- **M-1 Wrong-evidence sentence selection (16/24 failures).** Fix: cross-encoder reranker +
  sentence-level selection; report Recall@K per leg. Verify: wrong-evidence failures halved.
- **M-2 VIEWER PII exposure (R-01).** Fix: role-based field masking. Verify: VIEWER test asserts masked fields.
- **M-3 Refund separation of duties (R-03).** Fix: approver ≠ completer above threshold. Verify: transition test rejects same-actor completion.
- **M-4 Extraction sandbox/AV (R-05).** Fix: worker isolation, AV hook, decompression caps. Verify: malicious fixture rejected, ingestion still passes.
- **M-5 PostCSS advisories via Next.js (R-11).** Fix: upgrade Next.js to patched major. Verify: `npm audit` clean at high+.
- **M-6 Postgres fallback scaling.** Fix: require Qdrant in production profile; cap/log fallback use. Verify: fallback metrics/alerts; load test at 100k chunks.
- **M-7 Widget origin/key hardening (R-04).** Fix: mandatory widget key + per-agent origin allowlist. Verify: origin-mismatch test.
- **M-8 Escalation lexicon (manager/supervisor).** Fix: extend human-request patterns en+bn. Verify: F-AI-2 xfail passes.

## LOW
- **L-1 SSE streaming** for widget/inbox replaces polling. Verify: streamed turn test + fallback.
- **L-2 Redis-backed rate limiting.** Verify: multi-process limit test.
- **L-3 Phoenix OTLP instrumentation** (PII-safe attributes). Verify: spans visible in Phoenix for a test turn.
- **L-4 Alembic baseline revision** + deploy-time upgrade. Verify: fresh DB upgrades from empty to head; schema matches models.
- **L-5 Customer CRUD API/UI.** Verify: CRUD + isolation tests.
- **L-6 CORS tightening** per deployment. Verify: preflight tests.
- **L-7 Multi-org membership switching** at login. Verify: org-switch token test.

## INFORMATIONAL
- **I-1 Benchmark v2 (multi-turn)** as a new version; v1 stays frozen. Verify: v2 dataset + initial measured run published with caveats.
- **I-2 Screenshots/showcase** — genuine captures only; see `assets/screenshots/` when present.
