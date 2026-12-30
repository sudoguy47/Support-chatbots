# 3 — Hybrid RAG Retrieval Pipeline (CURRENT)

```mermaid
flowchart TD
    Q["Customer question + agent KB ids"] --> QP["Query processing<br/>rewrite/decomposition budget<Br/>[LLM-assisted when configured;<br/>lexical otherwise today]"]
    QP --> FILT["Server-built filter (always):<br/>organization_id + knowledge_base_id[]<br/>+ is_parent=false"]
    QP2["note: query rewriting is LLM-assisted when configured"] -.-> QP
    FILT --> QD{"QDRANT_URL set<br/>and reachable?"}
    QD -->|yes| HYB["Qdrant query_points:<br/>dense prefetch (cosine) + sparse-vector prefetch<br/>→ FusionQuery RRF → top-k ids"]
    HYB --> HYD["Hydrate text/titles from Postgres<br/>re-score: max(dense cosine, 0.9 × lexical containment)"]
    QD -->|no / error| FALL["Postgres fallback:<br/>embedding cosine + TF-IDF sparse<br/>RRF-fused (trace.fallback=true)"]
    FALL --> SCORE["Fused relevance score per chunk"]
    HYD --> SCORE
    SCORE --> THR{"score ≥ 0.20<br/>(MIN_CONTEXT_SCORE)?"}
    THR -->|no| NOC["No reliable context<br/>→ refuse / clarify / hand over"]
    THR -->|yes| CONF{"Top sources conflict<br/>or stale-only?"}
    CONF -->|yes| FLAG["conflict flag → surface it<br/>or escalate; never silently pick"]
    CONF -->|no| CTX["Context assembly:<br/>top chunks, citation stubs,<br/>untrusted-data framing"]
    CTX --> GEN["Generate extractive answer<br/>(or PydanticAI when configured)"]
    GEN --> VAL["Validate: citations ⊆ retrieved,<br/>claim provenance, no commitment<br/>patterns without verified state"]
    VAL -->|fail once| REGEN["Regenerate once, stricter"]
    VAL -->|fail again| HAND["Refuse-and-escalate / handover"]
    VAL -->|pass| ANS["Answer (ANSWERED ≠ resolved)"]
```

**Tenant boundary:** the filter is constructed in `domain/retrieval.py`; the LLM/client can
never supply or widen it.
