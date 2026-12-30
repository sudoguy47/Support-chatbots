# 13 — Deployment Architecture (CURRENT compose; production deltas marked)

```mermaid
flowchart TB
    subgraph host["Developer / production host (single-node compose today)"]
        WEB["web :3000<br/>Next.js"]
        API["api :8000<br/>FastAPI"]
        WRK["worker<br/>Temporal activities"]
        MCP["mcp-server :8001"]
        PG[("Postgres :15432→5432")]
        QD[("Qdrant :16333→6333")]
        RD[("Redis :16379→6379")]
        TM["Temporal :7233<br/>self-hosted"]
        PHX["Phoenix :6006<br/>(observability profile)"]
        VOL[("Volumes: pg/qdrant/redis/phoenix<br/>+ bind-mounted app code (dev)")]
    end
    USER["Browser / API clients"] --> WEB
    WEB --> API
    API --> PG & QD & RD
    API -.-> TM
    WRK --> TM & PG
    MCP --> PG
    API -.->|OTLP [PLANNED wire-up]| PHX
    VOL -.-> PG & QD & RD & PHX

    subgraph prod["[PLANNED] production deltas — config only, same images"]
        P1["Temporal Cloud OR HA self-hosted cluster (ADR-0001 gate)"]
        P2["Managed Postgres/Qdrant + backups/restore drills"]
        P3["S3-compatible object store (replaces local dir)"]
        P4["Edge TLS + Redis-backed rate limiting"]
        P5["Alembic upgrade head on deploy (AUTO_CREATE_TABLES=false)"]
    end
    prod -.-> host
```

Host ports are remapped on this dev machine only (15432/16333/16379); container-to-container
URLs use service names and standard ports.
