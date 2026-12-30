# 2 — Document Ingestion Pipeline (CURRENT)

```mermaid
flowchart TD
    SRC["Upload / URL (SSRF-guarded, per-hop) / Text / API"] --> SNIF{"Extension allowlist<br/>+ executable sniff<br/>routes/knowledge.py"}
    SNIF -->|reject| REJ["422 — no job created"]
    SNIF -->|ok| STAGE["Store original bytes<br/>local object store, sha256"]
    STAGE --> EXTdiff{"ExtractorPort<br/>domain/extraction.py"}
    EXTdiff -->|PDF/DOCX complex| DOC["Docling if optional extra installed<br/>else pypdf / docx-XML fallback<br/>(provenance recorded)"]
    EXTdiff -->|HTML/CSV/TXT/MD/JSON| LIGHT["Lightweight parsers"]
    DOC --> NORM["Normalise: sections + page map<br/>documents.extracted_text"]
    LIGHT --> NORM
    NORM --> CHUNK["Structure-aware chunking<br/>leaves ~260 tok + parents<br/>domain/chunking.py"]
    CHUNK --> EMB["Embed leaves<br/>hash (dev) / FastEmbed / hosted"]
    EMB --> PGW[("document_chunks<br/>in Postgres")]
    EMB --> QTRY{"Qdrant reachable?"}
    QTRY -->|yes| QUP["Upsert named dense+sparse<br/>payload: org_id, kb_id, ids"]
    QTRY -->|no| QSKIP["qdrant_indexed=false<br/>Postgres fallback serves queries"]
    PGW --> VERIFY{"Any error?"}
    QUP --> VERIFY
    VERIFY -->|yes| FAIL["documents.status=FAILED<br/>job error recorded (loud)"]
    VERIFY -->|no| READY["documents.status=READY<br/>ingestion_jobs=SUCCEEDED"]
    READY -.->|"Temporal IngestionWorkflow [thin today]"| TEMPW["app/worker.py activities<br/>mark running/done"]
```

Error path: failures set `FAILED` with `error_detail` and are visible in the Knowledge UI — never silent.
