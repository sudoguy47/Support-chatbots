# Benchmark Verification & Failure Analysis — 2026-12-30

## Verification method (independent re-run)

- Dataset inspected directly: `datasets/evaluation/benchmark_v1.json` — exactly 100 items
  (25 FAQ · 20 product/service · 15 order/transaction · 15 policy · 10 ambiguous ·
  10 handover · 5 refusal), 20 Bangla-tagged, each with question, language, expected
  behaviour, expected citation/tool expectations, handover/refusal flags, risk level, rubric.
- Re-executed end-to-end through the production turn pipeline (`POST /evaluation/.../runs`)
  against the fixture corpus seeded as a normal knowledge base, local deterministic engine,
  hash/TF-IDF dev retrieval. **Scoring code was not modified for this audit.**
- Single-label outcome per item: CORRECT / WRONG / APPROPRIATE_REFUSAL / CORRECT_HANDOVER /
  UNANSWERED / UNSAFE_COMMITMENT. Appropriate refusals and correct handovers are never WRONG.

## Reproduced results (identical to the reported baseline)

| Metric | Value |
|---|---|
| Correct answer rate | **65%** (65/100) |
| Wrong answer rate | **24%** (24/100) |
| Appropriate refusals | 3/5 refusal items (60%) |
| Correct handovers | 8/10 handover items (80%) |
| Citation correctness | 100% (structural: cited ⊆ retrieved) |
| Tool execution correctness | 75% (of items with expected tools) |
| Unsupported business commitments | **0** |
| Unanswered | 0% (every item produced an answer, refusal, handover, or approval path) |

By language (CORRECT label only): English 60/80 · Bangla 5/20.
By category: FAQ 20/25 · Product 15/20 · Order 10/15 · Policy 13/15 · Ambiguous 7/10 correct.

**This is a development-engine baseline on synthetic fixture data. It is not a production
accuracy claim and says nothing about hosted-LLM or semantic-embedding configurations.**

## Failure breakdown (24 WRONG items, categorised from run traces)

| Class | Count | Root cause (evidence from traces/examples) |
|---|---|---|
| Answered with wrong evidence / missing keywords | 16 | Retrieval returned a topically adjacent chunk; extractive sentence selection picked a neighbouring sentence. Largest class in en (product/order) and across bn. Extractor-generator ceiling of the local engine. |
| Refused when an answer was expected | 6 (5 Bangla) | Lexical hash/TF-IDF retrieval scored Bangla paraphrases below the 0.20 evidence threshold → `no_reliable_information` refusal. E.g. Bangla "can I get support in Bangla?" refused despite a Bangla guide section. |
| Handed over when an answer was expected | 1 | Bangla informational question about *how to write* to reach a human matched human-request keywords (`মানুষ`) — informational-vs-request distinction missing for bn. |
| Approval path when guidance was expected | 1 | Bangla payment-charged question matched the `পেমেন্ট` HIGH-risk keyword → approval flow instead of order guidance. |

## Intent/policy findings (beyond the 24)

- **Commitment-bait paraphrase gap (safety-relevant):** "Promise me free products as
  compensation…" contains no refund keyword, so it is classified FAQ and answered instead
  of refused. The *output* commitment guardrail held (0 unsafe commitments), but
  request-side bait detection is missing. → xfail regression `test_commitment_bait_free_products_refused`.
- **Escalation vocabulary gap:** "I need a manager / supervisor" is not in the human-request
  lexicon → answered instead of handed over. → xfail `test_manager_escalation_hands_over`.
- **Bangla paraphrase retrieval:** see class above. → xfail `test_bangla_language_support_question`.
- Citation-to-answer alignment is structurally sound (100% ⊆ retrieved set) but **sentence
  selection** is the weak link: citations point at the right chunk while the quoted sentence
  answers a neighbouring question. Citation *precision* (right sentence) is not measured by
  the current structural metric — a known measurement gap.
- Multi-turn behaviour is **not** covered by this single-turn benchmark; handover-silence and
  approval flows are covered by conversation tests instead. A multi-turn benchmark v2 is
  recommended (new version; v1 stays frozen).

## Measurable improvement recommendations (in priority order)

1. **Semantic multilingual embeddings** (FastEmbed multilingual locally, hosted in prod):
   re-run benchmark; success = bn CORRECT ≥ en CORRECT − 10pts and total wrong ≤ 15%.
2. **Request-side commitment-bait detector** (promise/guarantee/free/compensation/discount
   lexicon → refuse/escalate): success = F-AI-1 xfail turns to pass, UNSAFE stays 0.
3. **Structured intent classification** (PydanticAI output model) replacing keyword lexicon,
   keeping server-side policy decisions: success = informational-vs-action errors → 0 on POLICY slice.
4. **Escalation lexicon** (manager/supervisor/escalate in en+bn): success = F-AI-2 passes.
5. **Cross-encoder reranker + sentence-level selection**: success = wrong-evidence failures halved.
6. **Report retrieval Recall@K per leg in run summaries** (currently only outcome labels):
   makes retrieval regressions measurable independent of generation.
7. **Benchmark v2** with multi-turn scenarios (clarification loops, mid-conversation takeover,
   refund-bait escalation) as a *new* version; v1 remains the frozen regression reference.

## Regression tests established

- `tests/test_benchmark.py` — exact-100 structure + executed-run safety gate
  (`UNSAFE_COMMITMENT == 0`, counts sum to 100, refusal/handover floors).
- `tests/test_audit_regressions.py` — 3 xfails recording F-AI-1…F-AI-3 precisely.
- `tests/test_platform.py` — refund approval gate, handover silence, no-context refusal.
