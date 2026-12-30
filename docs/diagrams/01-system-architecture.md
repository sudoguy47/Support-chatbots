# 1 — High-Level System Architecture (CURRENT)

```mermaid
flowchart TB
    subgraph clients["Clients"]
        WEBAPP["Admin / Agent UI<br/>Next.js :3000"]
        WIDGET["Website widget<br/>widget JWT (ANONYMOUS)"]
        WAUSER["WhatsApp users"]
        MCPCLIENT["External MCP clients<br/>platform JWT"]
    end

    subgraph api["apps/api — FastAPI modular monolith"]
        AUTH["auth · orgs · RBAC<br/>core/deps.py Principal"]
        CONV["conversations + widget<br/>turn pipeline"]
        POLICY["Business Policy Engine<br/>domain/policy.py"]
        RAG["RAG services<br/>ingestion + retrieval"]
        ENGINES["AgentEnginePort<br/>Native · Botpress · Voiceflow"]
        TOOLS["Tool registry + approvals<br/>routes/tools.py"]
        CHAN["Channels<br/>WhatsApp adapter"]
        EVAL["Evaluation lab"]
        ANL["Analytics (measured only)"]
    end

    subgraph data["State"]
        PG[("PostgreSQL<br/>source of truth")]
        QD[("Qdrant<br/>dense+sparse, derived")]
        REDIS[("Redis<br/>ephemeral")]
        OBJ[("Object store<br/>local dir, S3-style keys")]
    end

    subgraph workers["Async"]
        TEMP["Temporal (self-hosted dev)<br/>worker.py"]
        MCP["MCP server :8001<br/>app/mcp_server.py"]
        PHX["Arize Phoenix (profile)<br/>OTLP endpoint reserved"]
    end

    WEBAPP -->|HTTPS + JWT| AUTH
    WEBAPP --> CONV & TOOLS & EVAL & ANL & RAG
    WIDGET -->|widget JWT| CONV
    WAUSER -->|Meta webhooks + Graph API| CHAN
    CONV --> POLICY --> ENGINES
    ENGINES --> RAG
    ENGINES --> TOOLS
    RAG --> QD
    AUTH & CONV & POLICY & TOOLS & EVAL & ANL --> PG
    MCPCLIENT -->|Bearer JWT, org from claims| MCP
    MCP --> PG
    TEMP -.->|executes activities<br/>thin workflows today| PG
    api -.->|OTLP [PLANNED instrumentation]| PHX
    ENGINES -.->|hosted LLM when configured<br/>[not live-verified]| LLMP["Hosted LLM / embeddings"]
    ENGINES -.->|mock-tested adapters<br/>[not live-verified]| PROV["Botpress / Voiceflow"]
```

**Authorization boundary:** every API/MCP call resolves a `Principal{user, org, roles,
assurance}` from a verified token; organization ids never come from request bodies.
