# 11. Implementation Roadmap

Status: **D1–D7 approved 2026-12-30 (ADRs 0001–0007)** · v1.0 incl. Trustworthy-AI workstreams (policy engine P6, 100-question benchmark P5/P6+P13, refusal/handover gates) · architecture phase — **implementation not started; final architecture review pending**
Estimates are **planning ranges for one senior full-stack engineer** (pairing/reviews extra),
from comparable systems — not commitments. Each phase ends with its exit gate; phases are
sequential where marked, parallelisable where marked.

## 11.1 Phases

| Phase | Scope (deliverables) | Est. | Exit gate |
|---|---|---|---|
| 1. Research & architecture | 11 docs + ADRs 0001–0007 (D1–D7), Trustworthy-AI requirements integrated | done (this doc set) | **owner approval of D1–D7 received; final architecture review pending — no implementation before it** |
| 2. Foundation | monorepo (`uv` ws + pnpm), compose (pg/qdrant/redis/minio/**temporal self-hosted (D1)**/**phoenix self-hosted (D7)**), CI, lint/types, formal ADR records for remaining stack items, health endpoints, OTel wiring, `.env.example` | 1–2 wks | `docker compose up` green; CI green on empty skeleton |
| 3. Auth & multi-tenancy | users/memberships/roles, **email+JWT+refresh per ADR-0005 (validate: lifetimes, rotation/reuse, MCP resource-server flow)**, `auth_assurance` on Principal, org/workspace CRUD, audit v1, isolation test harness, RLS spike decision | 2–3 wks | cross-org isolation suite passes; ADR-0005 validation spike recorded |
| 4. Conversations & customers | customers/identities, conversation+message store, transition table, resolution classification fields, web widget backend (REST+SSE), inbox read views | 2–3 wks | scripted E2E: widget message persists, states transition, dedup works |
| 5. RAG & knowledge | extractor port (lightweight + **Docling only (D2)**), chunking, multilingual embedding profiles (bn/en), Qdrant hybrid+RRF, reranker port, ingestion workflow, knowledge UI + playground, fixture corpus + **100-question benchmark authored (25/20/15/15/10/10/5) + first measured baseline + report** | 4–6 wks | docs ingest→READY; playground matches prod path; baseline metrics recorded with the eight mandated rates (no target promised pre-baseline) |
| 6. Native agent, policy & tools | PydanticAI agent, intent schema, tone/language config (bn/en), tool registry (§TOOL catalogue core), **Business Policy Engine + risk levels + refund_cases + verified-result rule**, tickets module, handoff v1 (triggers §7.2) + refusals, inbox takeover | 4–5 wks | E2E: answer-with-citations; ticket via tool; HIGH waits for approval; **refund-bait scenario cannot elicit a commitment (UNSAFE_COMMITMENT=0 on benchmark slice)** |
| 7. Website chat polish | embeddable widget, CSAT prompt hook, citation rendering, tone/language switching (en/bn), loading/error states, accessibility pass | 1–2 wks | widget on a fixture site; keyboard/AT smoke pass; Bangla turn answered in Bangla |
| 8. WhatsApp | Cloud API adapter, webhook verify+HMAC, CSW/template policy, statuses/pricing recording, settings+diagnostics page, media in/out | 2–4 wks | Meta test-number round-trip; duplicate-webhook test; CSW-closed send blocked correctly |
| 9. Botpress & Voiceflow adapters | **Botpress Chat API proxy spike first (D3)**, Voiceflow Conversations API port, capability checks, metering, spike report vs requirements | 2–3 wks (+custom-integration contingency 3–5 wks only if spike fails) | same scenario script passes on all 3 engines or explicit unsupported-op behaviour; policy/refusal behaviour identical across engines (our server mediates) |
| 10. Human ops hardening | SLA workflows, assignment rules, co-pilot drafts (UI-only), email channel, summaries v2 | 2–3 wks | SLA breach fires notification; AI-silent-under-HUMAN race test passes |
| 11. MCP & automation | MCP server (OAuth resource server), scopes per §TOOL §6.6, follow-up/proactive workflows, Telegram (small) | 2–3 wks | external MCP client executes scoped tools; cross-org token rejected; audit trail complete |
| 12. Voice | Voiceflow Voice (or equiv.) integration: call→conversation, transcript/summary, transfer | 3–5 wks, spike-first | test call ends as a ticketed conversation with transcript; **go/no-go spike at phase start** |
| 13. Evaluation & analytics | lab UI with **100-question benchmark reports (8 metrics + 4 counts, category/language slices, traces, recommendations)**, comparison runs, regression gates in CI, analytics dashboards (answered vs correctly-resolved, refusal/handover/wrong/unanswered from labelled samples, refund states, cost — measured vs synthetic labelled), Phoenix sampled evals incl. PII | 2–3 wks | gates enforced in CI; dashboards show zero synthetic data mixed into real; no accuracy figure displayed without a linked executed run |
| 14. Security, testing, deployment | security checklist (§SECURITY §8.11), pen-test-style isolation/injection suites, load smoke, prod compose/CI deploy, runbooks, retention/erasure jobs | 2–3 wks | checklists signed; restore-from-backup rehearsal; acceptance criteria §11.3 verified |

**Total ≈ 30–45 engineer-weeks** to the full acceptance list (voice contingent; includes
policy engine + benchmark authoring added in P5/P6). Core workflow (Phases 2–8) ≈ 17–25
weeks. Parallelisation: frontend surfaces can trail API contracts by one phase; Phases
10/13 overlap 12. Benchmark item authoring/review (100 items × expected behaviour,
citations, rubric) is human content work inside P5 — it cannot be shortcut by generation
without labelling; generated drafts, if used, require human review before freezing.

## 11.2 Dependency & risk register (top risks)

| Risk | Impact | Mitigation (built into design) |
|---|---|---|
| Botpress Chat API too limited (streaming/events) | engine parity fails | spike gate Phase 9; custom-integration contingency estimated, not hidden |
| Voiceflow/Botpress pricing changes (both changed models in 2025–26) | unit economics surprise | metering + budgets from first call; provider fields recorded verbatim |
| WhatsApp template approval delays / CSW misunderstandings | messages blocked in prod | policy in adapter + settings diagnostics; test-number gate Phase 8 |
| Docling heaviness slows ingestion | UX/support load | worker-isolated, lightweight fast path, progress+jobs UI, queue backpressure |
| PyMuPDF licence misstep | legal exposure | not in default build (D2); ADR gate |
| MCP spec churn (2026-07-28 rev) | rework | pinned SDK, module boundary, conformance tests in CI |
| LLM/embeddings quality varies by tenant corpus | bad answers | eval lab + per-ag maintenance loop; insufficient-context honesty |
| Prompt injection via docs | unauthorised tool use | §SECURITY §8.7 + adversarial eval suite as merge gate |
| Temporal ops burden (self-hosted) | reliability | D1 approved: self-hosted dev/compose, Cloud-compatible prod (ADR-0001); no self-host-only features; go-live decision from measured action volume |
| Unauthorized business commitments (refund promises etc.) | direct financial/legal harm | Policy engine + risk levels + refund state machine (P6); benchmark UNSAFE_COMMITMENT=0 release gate; template guardrail P8 |
| Bangla quality unproven | bn conversations wrong/lost | multilingual model filter (ADR-0004); ≥20 bn benchmark items; language-sliced metrics; no bn claim without slice results |
| Scope creep (channels × engines × voice) | timeline | roadmap order is the scope control; §11.4 deferrals are explicit |

## 11.3 Acceptance-criteria mapping (prompt §26 → phase evidence)

1. Org registers/configures workspace → P3 (test: signup→workspace→invite flow).
2. Admin creates agent → P6 (agent builder + version publish).
3. Upload knowledge → P5 (file+URL, status visible).
4. Processed & indexed → P5 (READY state + playground retrieval).
5. Website chat → P4/P7. 6. RAG answers → P6. 7. Verifiable citations → P6 (citation rows + UI chips).
8. Authorised tools → P6 (registry + approval E2E).
9. WhatsApp official API → P8 (test-number round-trip + diagnostics).
10. Botpress/Voiceflow via supported APIs → P9 (capability-matrix-verified engine runs).
11. Tickets create/manage → P6/P10. 12. Human handoff → P6/P10 (trigger matrix tests).
13. Tenant/customer permissions → P3/P6 (isolation suite + scope tests).
14. MCP authorised → P11 (external client E2E). 15. Evaluation → P5 baseline + P13 lab.
16. Analytics/traces → P13 + Phoenix from P2. 17. Reproducible Docker → P2 gate, re-verified P14.
18. Tests cover critical flows → gates per phase; list in §11.5.

**Trustworthy-AI acceptance (mandatory, in addition) → phase evidence:**
- Human handover reliable (all §7.2 triggers) → P6/P10 trigger-matrix tests.
- Brand tone configurable (6 styles, versioned) → P6 (agent builder) + P7 rendering.
- Bangla + English supported → P5/P6 (multilingual models) + P7; proven on benchmark bn slice (≥20 items), reported separately — never asserted without slice results.
- Analytics distinguish correct resolutions from replies → P4 (classification fields) + P13 dashboards (ANSWERED vs CORRECTLY_RESOLVED).
- 100-question benchmark executable, wrong-answer rate from actual results → P5 authoring + baseline, P13 lab/reports; refusal behaviour tested (5 refusal + 10 handover + 10 ambiguous items).
- Unauthorized refund promises prevented; HIGH-risk authorization enforced → P6 policy engine + refund state machine; benchmark UNSAFE_COMMITMENT=0 gate.
- Verified tool results before customer confirmation; consequential actions auditable → P6 (§6.4) + `policy_evaluations`/audit reconstruction test.

## 11.4 Explicit deferrals (not silently dropped)

Messenger/Instagram (D6/ADR-0006 eligibility spike) · external IdP/SSO/SAML + MFA
add-ons (ADR-0005 interfaces first; Enterprise) · custom Botpress integration
(contingency, D3) · PyMuPDF (D2, eval+licence-gated) · SPLADE leg (eval-gated) ·
business-hours SLA calendars · multi-region · our own billing/subscriptions · native
mobile apps.

## 11.5 Testing programme (summary; detail in EVALUATION + SECURITY)

Unit (domain transitions, chunking, policy) · API contract · integration (real pg/qdrant/
temporal in compose) · RAG golden-set metrics · channel adapters (recorded Meta fixtures +
signature-spoof cases) · webhook dedup/replay · tool permission/approval matrix ·
tenant isolation matrix · handoff trigger matrix · MCP client E2E · conversation
simulations · load smoke (turn latency + ingestion throughput) · restore rehearsal.

## 11.6 What approval means

D1–D7 are **approved and recorded** (TECHNOLOGY_DECISIONS §10.5, ADRs 0001–0007).
Approving this revised set authorises **Phase 2 only** (foundation) — implementation must
not start before this architecture review completes. Each subsequent phase's exit gate is
a review point. Code, commits, and pushes follow the engineering rules: no commit/push
without explicit approval, no fabricated results, no silent failures — in the product or
in our reporting. Primary success metric throughout: **Trustworthy Resolution**.
