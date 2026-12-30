# 11 — Temporal Workflow Architecture (CURRENT: thin; PLANNED: deeper)

```mermaid
flowchart LR
    subgraph temporal["Temporal server (self-hosted dev; Cloud-compatible prod)"]
        TQ["Task queue:<br/>support-platform"]
        NS["Namespace: default"]
    end
    API["API (FastAPI)"] -.->|"start/signal [wiring partial today]"| TQ
    W["Worker: python -m app.worker<br/>IngestionWorkflow<br/>ApprovalWaitWorkflow"]
    W --> TQ
    W --> ACT["Activities:<br/>mark_ingestion_running/done<br/>(Postgres job rows)"]
    ACT --> PG[("Postgres<br/>business truth")]
    API -->|"inline ingestion fallback<br/>when Temporal unreachable"| ING["ingest service<br/>services/knowledge.py"]
    ING --> PG

    subgraph planned["[PLANNED] deeper workflows"]
        SLA["SlaWatchWorkflow per ticket<br/>timers → breach notifications"]
        CONVW["ConversationEntityWorkflow<br/>inactivity / CSW / auto-close timers"]
        APPR["ApprovalWaitWorkflow (exists)<br/>durable human decision wait"]
        EVALW["EvalRunWorkflow"]
    end
    planned -.->|"requires wiring +<br/>worker deployment"| W
```

Design rule: Temporal holds *execution* state; Postgres rows remain the business truth and
are reconciled from activity writes. ADR-0001 records the hosting decision and revisit trigger.
