# ADR-0002 — Document Extraction: Docling Only for v1 (D2)

Status: **Accepted** · 2026-12-30 · Owner-approved

## Context
Docling (MIT) handles PDF/DOCX/XLSX/HTML/images with layout, tables and OCR, but is heavy
(Torch pipeline, GB-scale install, slow cold start). PyMuPDF is fast and light but licensed
AGPL-3.0 or commercial (Artifex) — AGPL is problematic for a closed-source SaaS service.

## Decision
- v1 extraction = `ExtractorPort` with two implementations: a lightweight path
  (TXT/MD/HTML/CSV/XLSX, no ML deps) and **Docling** for PDF/DOCX/complex layouts,
  running only in the worker.
- PyMuPDF is **not** in the default build. It may be added only if a recorded extraction
  evaluation shows a concrete quality/throughput gap **and** the licence route
  (commercial licence accepted, or AGPL deployment approved by owner) is settled first.

## Consequences
- Legal-by-default; API image stays lean; Docling's weight is isolated in the worker.
- Extraction quality becomes an evaluated comparison (Phase 5), so any future change is
  evidence-based.
- Risk accepted: Docling CPU throughput on large corpora — mitigated by job queueing,
  progress reporting, and the lightweight fast path where structure is simple.
