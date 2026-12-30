# 4. RAG Architecture

Status: **D1–D7 approved 2026-12-30** · v1.0 (Docling-only v1 per ADR-0002; multilingual bn/en embedding constraint §4.5; conflict/outdated handling §4.7) · pending final architecture review

The knowledge engine is ours, independent of Botpress/Voiceflow KBs. Providers' KBs are used
only for agents whose engine is that provider (CHANNEL doc §5).

## 4.1 Pipeline

```
upload/URL/API ─▶ EXTRACT ─▶ NORMALISE ─▶ CHUNK ─▶ EMBED ─▶ INDEX (Qdrant)
                    │            │           │         │
                    └─ extractor port   structure   dense+sparse
                       (§4.2)          (§4.3)      (§4.4)
query ─▶ rewrite/decompose (§4.5) ─▶ hybrid retrieve (RRF) ─▶ rerank ─▶
         context assembly (§4.6) ─▶ generate ─▶ citation validation (§4.7)
```

Ingestion runs as Temporal activities (extraction is CPU/ML-heavy and long; retries and
progress reporting come free). Every stage transition updates `documents.status` and emits
an `ingestion_jobs` row — failures are visible in the dashboard with the real error.

## 4.2 Extraction — the Docling/PyMuPDF decision (load-bearing)

| | Docling | PyMuPDF / PyMuPDF4LLM |
|---|---|---|
| Licence | MIT | **AGPL-3.0 or commercial (Artifex)** — AGPL is a problem for a closed-source SaaS distributing a service; needs legal decision or paid licence |
| Formats | PDF, DOCX, XLSX, PPTX, HTML, images, CSV, … | PDF-centric; Office via paid add-on |
| Strength | layout/reading-order/tables/OCR, structured DocLang output | speed, small footprint, precise page grounding |
| Cost | heavy: Torch pipeline, GB-scale install, slow cold start (measured ~seconds/page-class on CPU in independent benchmarks) | light, fast |
| Maturity | LF AI & Data Foundation project | mature MuPDF engine |

**Decision (approved, D2 / ADR-0002): Docling only for v1.** An `ExtractorPort` with:
1. `LightweightExtractor` for TXT/MD/HTML/CSV/XLSX (no ML deps, fast path),
2. `DoclingExtractor` for PDF/DOCX/complex layouts (MIT, runs in the worker — its
   heaviness is isolated there, never in the API image),
3. `PyMuPDFExtractor` **not in v1** — added only if extraction evaluation demonstrates a
   concrete need **and** the licence route (commercial licence, or AGPL-accepted
   deployment) is settled first.

This keeps us legal by default and lets us A/B extraction quality per corpus later —
extraction quality is evaluated, not assumed (EVALUATION doc §9).

URL ingestion: fetch with SSRF protections (allowlist schemes, block private ranges,
size/time limits, robots respect), content-type sniffing, then the same extractor path.
Re-sync: hash/etag change detection; unchanged → no-op job recorded as such.

## 4.3 Normalisation & metadata

Output of extraction is a canonical structured document (sections tree: headings, paragraphs,
tables, lists, page mapping) stored as JSON in S3 (`extracted_object_key`) + rendered
Markdown for preview. Metadata extracted/preserved: title, section path, page range,
language, source URL, effective dates if present, org/KB ids, doc version/hash.
No chunking happens on raw flattened text.

## 4.4 Chunking — structure-aware, parent-child, table-aware

- **Leaf chunks** (embedded & retrieved): target ~300–500 tokens (configurable per KB),
  split on section → paragraph → sentence boundaries; never split mid-table-row-group.
- **Parent chunks**: the containing section (up to ~1500 tokens) stored with
  `parent_chunk_id`; retrieval returns leaves, context assembly may expand to parent
  (§4.6). Parents are not embedded (they are fetch-by-id from Postgres).
- **Tables**: a table + its header/caption is one chunk when ≤ limit; larger tables split
  by row groups, each chunk repeating the header row. CSV/XLSX: header row repeated per chunk.
- **Overlap**: small (10–15%) at paragraph boundaries only, to bound index size.
- Semantic chunking (embedding-based boundaries) is a Phase-2 experiment behind the same
  port, adopted only if eval shows a gain — noted as a SHOULD, not a default.

Chunk provenance is mandatory: every chunk knows document, section path, page range.

## 4.5 Embedding & indexing

- **Embedding profiles** pin (provider, model, version, dimension, normalisation). A KB is
  bound to one profile. Changing profile = new Qdrant generation + re-embed job; queries
  never mix dimensions.
- Providers behind a port (D4/ADR-0004): hosted APIs (OpenAI/Gemini/Anthropic-compatible/…)
  or local FastEmbed models. **Dev default: hosted LLM + local FastEmbed** (no embedding key,
  works offline). The FastEmbed model chosen for dev must be a multilingual model
  (e.g. a BGE-multilingual / multilingual-MiniLM class model), because Bangla+English is a
  v1 requirement — en-only models (e.g. all-MiniLM-L6-v2) are not acceptable defaults.
  Production model is selected from measured benchmark results including the Bangla slice
  (EVALUATION §9.4), recorded per ADR-0004; never from vendor claims.
- Language metadata per chunk (`language` payload); retrieval may filter/boost by query
  language but cross-language matches (bn question → en doc and vice versa) must work —
  verified by benchmark items, not assumed from model cards.
- **Sparse**: Qdrant BM25 via `TextQuery` (no extra model) as default; SPLADE as an optional
  second sparse leg if eval justifies it.
- Upserts are idempotent on chunk id + content hash; re-ingest of unchanged hash is a no-op.

## 4.6 Retrieval

1. **Query processing** (LLM-assisted, budgeted): rewrite (resolve pronouns against
   conversation summary), multi-query expansion (≤3 variants), decomposition for
   multi-part questions. Each variant is retrieved separately; results fused. Skipped when
   the question is already short/factual (cost/latency guard).
2. **Hybrid prefetch** (single Qdrant `query_points` call): dense prefetch + sparse
   prefetch, each with *server-built* filter `{organization_id, knowledge_base_id ∈ agent's
   KBs, index_generation = current, document status = READY}` and per-leg limits
   (default 20/leg, tuned by eval).
3. **Fusion**: Reciprocal Rank Fusion (`FusionQuery(RRF)`). Qdrant's default k=2 differs
   from the original paper's k≈60 — treat k and leg weights as **tuned parameters** set
   from the golden dataset, never defaults-by-faith (Qdrant's own tuning guidance).
4. **Reranking**: cross-encoder over fused top-30 → top-k (default k=5, per-agent config).
   Port: local BGE-reranker-class model or hosted rerank API; falls back to RRF order if
   the reranker is unavailable (degraded mode is announced in the trace, not silent).
5. **Context assembly**: dedupe by chunk/parent, expand to parents where the leaf lacks
   antecedents, order by document reading order within sources, pack under a token budget,
   attach citation stubs `[id]` with document title + page. Retrieved text is wrapped as
   **untrusted data** in the prompt (SECURITY §8.7) — instructions inside documents are content, not commands.
6. **Conflict & staleness detection**: if top-ranked chunks from different sources disagree
   on the asked fact/policy, or all supporting chunks are past their effective date, the
   retrieval result carries `conflict`/`stale_only` flags into generation. The model is
   then required to surface the conflict (or decline) per CONVERSATION §3.4.1 — silently
   picking the higher-ranked source is a defect, tested by benchmark policy items (§9.4).

Metadata filters exposed to admins (category, language, date) are applied server-side;
the LLM may *propose* filter values via structured output, our code validates them against
the KB's allowed facet values before use.

## 4.7 Generation & citation validation

- Model must answer from context; structured output includes `answer`,
  `citations: [{chunk_id, claim_span}]`, `confidence`, `insufficient_context: bool`.
- **Validation (deterministic, not vibes):** every cited chunk_id ∈ retrieved set;
  citation spans exist; spot-check entailment only via a *separate* judge call in eval/
  sampled production audit — runtime path uses the cheap structural checks + a
  "no-context → must decline" rule.
- If `insufficient_context`, conflict/stale flags set, or validation fails: one regeneration
  attempt with a stricter prompt; then clarify, refuse-and-escalate, or hand over per policy
  (CONVERSATION §3.4.2). The model is instructed — and structurally supported — to say "I
  don't have reliable information on that" instead of inventing. An answer that states a
  policy *explanation* (e.g. how refunds work) must never slide into a case *commitment*
  (e.g. "you will be refunded") — that boundary is enforced by claim/commitment checks
  (CONVERSATION step 9, TOOL §6.3.1), and benchmark policy items probe exactly this line.
- Citations render in UI as chips linking to the source document + page; on WhatsApp as
  `[Source: Title, p.12]` footnotes (configurable per channel).

## 4.8 RAG playground & testing hooks

Admin UI: pick KBs + config, ask questions, see retrieved legs (dense/sparse/fused/reranked
with scores), assembled context, answer, citations, latency, token/cost estimate. This is
the same code path as production retrieval — no parallel test implementation.

## 4.9 Deletion & re-indexing

Delete document → tombstone in Postgres → Temporal job deletes Qdrant points then S3
originals → verifies zero points remain for the document (query count) → marks complete.
Re-index = new generation for affected docs, cut-over by filter flip, cleanup old points.
Both operations are idempotent and journalled in `ingestion_jobs`.
