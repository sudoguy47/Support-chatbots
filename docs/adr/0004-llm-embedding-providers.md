# ADR-0004 — LLM & Embedding Providers: Configurable, Chosen by Measurement (D4)

Status: **Accepted** · 2026-12-30 · Owner-approved

## Context
Provider capabilities/pricing change frequently (all verified 2026-12-30 ⚠️ re-verify at pin
time). PydanticAI gives provider-independent model strings; embedding choice locks vector
dimension per Qdrant collection, and Bangla+English support (Trustworthy-AI §1.B) constrains
embedding/LLM selection to multilingual-capable models.

## Decision
- LLM and embedding providers are **configuration**, behind ports; no provider SDK types
  leak outside adapter modules.
- **Development default:** a hosted LLM (provider key via env) + **local FastEmbed**
  embeddings (works offline, no key, reproducible in compose).
- **Production selection:** made from 100-question benchmark + retrieval-baseline
  measurements (EVALUATION doc), recorded as a follow-up ADR amendment with numbers —
  never from vendor marketing claims.
- Embedding profile = (provider, model, version, dimension); changing it triggers a new
  Qdrant index generation + re-embed job (RAG doc §4.5).

## Consequences
- Dev runs without paid keys for embeddings; demos work offline.
- Multilingual (bn/en) capability is a hard filter on candidate models, verified on the
  benchmark's Bangla slice before adoption.
- Cost per conversation is measured (`usage_events.cost_source`) per provider/model — >
  the "cheapest" provider is chosen on measured cost-at-quality, not list price.
