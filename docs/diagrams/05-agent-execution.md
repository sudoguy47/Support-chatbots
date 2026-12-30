# 5 — AI Agent Execution Workflow (CURRENT, `services/chat.py`)

```mermaid
flowchart TD
    IN["InboundEvent (normalised)"] --> PERS["Persist user message<br/>(idempotent per channel)"]
    PERS --> GUARD{"control == HUMAN?"}
    GUARD -->|yes| PONLY["Persist only + notify assignee<br/>AI sends nothing"]
    GUARD -->|no| CLASS["Classify intent + language<br/>domain/policy.py (lexical today;<br/>structured LLM when configured)"]
    CLASS --> RETR["Retrieve (diagram 03)"]
    RETR --> POL{"Policy Engine decision"}
    POL -->|DENY_REFUSE| REF["Refuse politely + ticket<br/>+ handover (correct outcome)"]
    POL -->|ESCALATE_HANDOVER| HAND["Handover package + ticket<br/>AI stops (control=HUMAN)"]
    POL -->|REQUIRE_HUMAN_APPROVAL| APPR{"Tool in agent allowlist?"}
    APPR -->|no| DENY["Tool DENIED (audited)<br/>refuse-and-escalate"]
    APPR -->|yes| PEND["tool_execution=PENDING_APPROVAL<br/>refund_case=REQUESTED (if refund)<br/>control=PAUSED, 'specialist will confirm'"]
    POL -->|ALLOW| DRAFT["Compose draft<br/>extractive local / PydanticAI"]
    DRAFT --> VAL["Validate citations, claim provenance,<br/>commitment patterns"]
    VAL -->|commitment fired| GUARD2["Never send it:<br/>high-risk refusal + handover"]
    VAL -->|pass| RECHECK{"Fresh DB control<br/>still not HUMAN?"}
    RECHECK -->|human took over mid-turn| DISCARD["Discard draft to INTERNAL note"]
    RECHECK -->|ok| SEND["Deliver via ChannelPort<br/>(WhatsApp: CSW/template rules)"]
    SEND --> LEARN["Summary, usage events,<br/>resolution classification update"]
```

Human intervention points: approvals (diagram 6), takeover/resume (diagram 7), and ticket work.
The LLM never executes code/SQL/arbitrary HTTP — only registry tools, and only through policy.
