# ADR-0007 — Arize Phoenix: Self-Hosted Initially (D7)

Status: **Accepted** · 2026-12-30 · Owner-approved

## Context
Phoenix provides OpenTelemetry-native LLM tracing and evaluators (incl. PII detection).
Traces can contain conversation content, so hosting choice is also a data-residency choice.

## Decision
- Self-host Phoenix in Docker Compose (dev) and in-cluster/on-prem for production v1,
  receiving traces via OTLP (`phoenix.otel` / OpenInference instrumentation).
- Default trace payloads are **PII-safe**: ids, hashes, scores, timings — conversation
  text only under explicit per-org opt-in with retention limits (SECURITY doc §8.5).
- Our evaluation lab (EVALUATION doc) remains the system of record for gated benchmark
  decisions; Phoenix sampled evaluators supplement online quality signals.

## Consequences
- Full data control; zero per-trace vendor cost; ops cost accepted knowingly.
- Revisit trigger: managed Phoenix/Arize offers compliance or scale we cannot match
  operationally — migration is config-level (OTLP endpoint), no code change.
