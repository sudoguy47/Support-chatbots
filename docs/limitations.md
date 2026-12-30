# Known Limitations (v1, audit-verified 2026-12-30)

1. **Extractive local engine** — by default the agent composes answers extractively from
   retrieved sentences. Hosted LLM generation (PydanticAI) is config-gated and not
   live-verified; the extractive path is the tested fallback.
2. **Development hash+TF-IDF embeddings** — lexical only; Bangla paraphrase retrieval is
   weak (benchmark: Bangla CORRECT 5/20). Semantic quality requires FastEmbed multilingual
   or a hosted provider, selected by measurement (ADR-0004).
3. **Optional hosted embedding providers** — ports implemented, not exercised live.
4. **Local directory-based object storage** — S3-style keys under `OBJECT_STORE_DIR`.
   MinIO's Docker Hub image was withdrawn upstream; no MinIO service ships. Production
   should point `S3_ENDPOINT` at an S3-compatible store behind the same interface.
5. **Optional Docling** — not in the default API image (heavy Torch footprint). PDF
   extraction falls back to `pypdf` (PyMuPDF-the-library is *not* used; see ADR-0002 licence gate).
6. **Thin Temporal workflows** — ingestion bookkeeping + approval-wait workflow exist and the
   worker polls locally; SLA/conversation-entity/eval workflows are designed, not wired.
   The API runs ingestion inline when Temporal is unreachable.
7. **REST polling instead of implemented SSE** — widget/inbox streaming is designed
   (CONVERSATION §3.7) but the demo UI uses request/response + polling.
8. **Mock-tested external integrations** — WhatsApp, Botpress, Voiceflow, hosted LLM and
   hosted embeddings are implemented and mock/locally tested, **not live-verified**.
9. **Voice integration not connected** — designed provider-led (Voiceflow Voice); no telephony.
10. **Alembic migration limitations** — environment + template included; dev uses
    `AUTO_CREATE_TABLES=true`. Generate and commit the initial revision before production.
11. **Rate limiting is in-memory per process** — move to Redis/edge for multi-instance deploys.
12. **Phoenix receives no spans yet** — the stack runs; OTLP instrumentation is pending.
13. **VIEWER role sees full conversation PII** — masking layer planned (audit R-01).
14. **Single-primary-organization login** — multi-org users land on their first membership;
    org switching is not yet exposed.
15. **Benchmark is single-turn, synthetic-fixture** — multi-turn and production-sample
    coverage are roadmap items; dev-engine numbers are not production accuracy claims.
16. **Dev compose credentials** (`support` database, host-published data ports, root
    containers) are for local use only — production hardening is in `docs/deployment/`.
17. **Customer management is minimal** — customers/channel identities are created through
    conversation payloads; there is no standalone customers CRUD UI/API in v1.
