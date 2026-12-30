# 4 — Customer Conversation Lifecycle (CURRENT)

```mermaid
stateDiagram-v2
    [*] --> NEW
    NEW --> ACTIVE: first turn processed
    ACTIVE --> ANSWERED_HOLD: AI reply sent<br/>(resolution_status=ANSWERED<br/>≠ resolved)
    ANSWERED_HOLD --> AI_RESOLVED: verified outcome<br/>(tool/customer/agent confirmed<br/>or no-reopen window)
    ANSWERED_HOLD --> ACTIVE: customer replies again<br/>(reopen within window tracked)
    ACTIVE --> HUMAN_ACTIVE: handover trigger<br/>or agent takeover (control=HUMAN)
    HUMAN_ACTIVE --> ACTIVE: agent resumes AI<br/>(explicit action only)
    ACTIVE --> PAUSED_STATE: HIGH-risk approval pending<br/>(control=PAUSED)
    PAUSED_STATE --> HUMAN_ACTIVE: approver decides<br/>(control=HUMAN, case advances)
    AI_RESOLVED --> CLOSED: inactivity timeout<br/>(>24h default, per org/channel)
    HUMAN_ACTIVE --> RESOLVED: agent resolves<br/>(resolution_source=AGENT_CONFIRMED)
    CLOSED --> ACTIVE: new inbound reopens<br/>(history preserved)
    RESOLVED --> CLOSED: timeout

    note right of ACTIVE
        control axis is orthogonal:
        AI | HUMAN | PAUSED
        checked at turn start AND
        re-checked before send (mid-turn takeover)
    end note
```

Resolution classification lives on `conversations.resolution_status` with a
`resolution_source`; merely sending a reply never sets `CORRECTLY_RESOLVED`.
