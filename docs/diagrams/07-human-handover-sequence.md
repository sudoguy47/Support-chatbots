# 7 — Human Handover Sequence (CURRENT)

```mermaid
sequenceDiagram
    autonumber
    participant C as Customer (channel)
    participant API as Conversation service
    participant POL as Policy Engine
    participant DB as Postgres
    participant AG as Human agent (Inbox UI)

    C->>API: message (any channel)
    API->>DB: persist inbound (idempotent)
    API->>POL: classify + evaluate triggers
    alt explicit human request / low confidence / HIGH-risk approval / tool failure / conflict
        POL-->>API: ESCALATE_HANDOVER or REQUIRE_HUMAN_APPROVAL
        API->>DB: create ticket, handoff_reason_code/detail,<br/>control=HUMAN (or PAUSED for approvals)
        API->>DB: handoff package: intent, attempts,<br/>evidence+citations, tool/policy traces, unresolved
        API-->>C: "connecting you with a specialist…" (brand tone)
        Note over AG: inbox SSE/polling shows handover,<br/>priority, SLA clock
        AG->>API: takeover / reply as human
        C->>API: follow-up message
        API->>DB: persist only (control=HUMAN)<br/>AI sends nothing
        AG->>API: resume-ai (explicit) OR resolve
        alt resume-ai
            API->>DB: control=AI, state=ACTIVE<br/>(transcript + package become context)
        else resolve
            API->>DB: resolution=CORRECTLY_RESOLVED<br/>(source=AGENT_CONFIRMED)
        end
    else normal grounded answer
        API-->>C: validated answer with citations
    end
```

Mid-turn race: the AI re-reads `control` from the DB immediately before sending; if a human
took over during generation, the draft is discarded to an INTERNAL note (diagram 5).
