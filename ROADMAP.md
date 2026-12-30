# Roadmap

Ordered by risk reduction. Each item ends at a verification gate; dates are intentionally
absent until the owner schedules them (estimates live in `docs/architecture/IMPLEMENTATION_ROADMAP.md`).

## Next (verification spikes)
1. **Live provider verification** — WhatsApp with a real Meta test number; Botpress Chat API
   spike vs requirements (ADR-0003 gate); Voiceflow Conversations/KB with a real workspace.
2. **Semantic multilingual embeddings** (FastEmbed multilingual dev, hosted prod candidates)
   selected by benchmark re-runs; gate: Bangla slice within 10pts of English, wrong ≤ 15%.
3. **Intent safety fixes** — commitment-bait request detector, manager/supervisor escalation
   lexicon, informational-vs-action classification (xfails F-AI-1…F-AI-3 → passes).

## Following (hardening)
4. Hosted LLM via PydanticAI as primary generator (extractive fallback retained), with
   citation/commitment validation unchanged; re-run benchmark before/after.
5. SSE streaming for widget + inbox (design in CONVERSATION §3.7); Redis-backed rate limiting.
6. Temporal deepening: SLA watch workflows, conversation entity timers, approval wiring from API.
7. Phoenix OTLP instrumentation on agent/RAG/tool spans (PII-safe attributes).
8. Alembic initial revision + production deploy path (`AUTO_CREATE_TABLES=false`,
   restore rehearsal); non-root containers; internal-only data ports.
9. VIEWER PII masking; refund separation-of-duties; extraction AV/sandbox.

## Later (gated spikes)
10. Voice via Voiceflow Voice (provider-led): call → conversation/transcript/ticket, go/no-go spike first.
11. Messenger/Instagram eligibility spike (ADR-0006) — only with verified Meta access.
12. External IdP/SSO/MFA behind the Principal interfaces (ADR-0005 extensibility).
13. Benchmark v2: multi-turn scenarios + production-sample labelling (v1 stays frozen).
