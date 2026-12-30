# 6 — Refund Approval State Machine (CURRENT)

```mermaid
stateDiagram-v2
    [*] --> REQUESTED: customer asks (chat/API)<br/>AI records request only —<br/>NOT eligibility, NOT approval
    REQUESTED --> ELIGIBILITY_CHECKING: human approves proceeding<br/>(tool decision APPROVE, SUPPORT_MANAGER+)
    REQUESTED --> REJECTED: human rejects pending tool
    ELIGIBILITY_CHECKING --> ELIGIBLE: verified tool/human evidence
    ELIGIBILITY_CHECKING --> NOT_ELIGIBLE: verified evidence
    ELIGIBILITY_CHECKING --> PENDING_APPROVAL: amount/approval needed
    ELIGIBLE --> PENDING_APPROVAL: amount/approval needed
    PENDING_APPROVAL --> APPROVED: human approver recorded<br/>(approved_by_user_id)
    PENDING_APPROVAL --> REJECTED: human declines
    APPROVED --> PROCESSING: payments team begins<br/>(external reference recorded)
    PROCESSING --> COMPLETED: external system confirms<br/>(completed_at; amount = verified_amount)
    PROCESSING --> FAILED: external failure
    FAILED --> PROCESSING: retry with new evidence
    COMPLETED --> [*]
    NOT_ELIGIBLE --> [*]
    REJECTED --> [*]

    note right of APPROVED
        Customer-facing language mirrors the CURRENT state only:
        REQUESTED  -> "request received, being checked"
        APPROVED   -> "approved, processing may follow"
        COMPLETED  -> "completed" (verified amount)
        Never: "your refund is approved" from a request.
    end note
```

Transitions are `POST /refund-cases/{id}/transition` (SUPPORT_MANAGER+, forward-only map in
`routes/tickets.py`) or the tool-approval decision (`routes/tools.py`). The LLM can initiate
REQUESTED via `request_refund` (HIGH, approval-gated) and can do nothing else to the case.
Residual gap (audit): approver and completer can be the same human — separation-of-duty
enforcement is planned, not implemented.
