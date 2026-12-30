# 12 — Database ERD (CURRENT, abbreviated from `db/models.py`)

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ WORKSPACES : contains
    ORGANIZATIONS ||--o{ MEMBERSHIPS : grants
    USERS ||--o{ MEMBERSHIPS : has
    USERS ||--o{ REFRESH_TOKENS : owns
    ORGANIZATIONS ||--o{ CUSTOMERS : owns
    CUSTOMERS ||--o{ CHANNEL_IDENTITIES : identified_by
    CUSTOMERS ||--o{ CONVERSATIONS : participates
    ORGANIZATIONS ||--o{ CONVERSATIONS : scopes
    CONVERSATIONS ||--o{ MESSAGES : contains
    MESSAGES ||--o{ MESSAGE_CITATIONS : cites
    DOCUMENT_CHUNKS ||--o{ MESSAGE_CITATIONS : "cited chunk"
    CONVERSATIONS ||--o{ TICKETS : spawns
    CUSTOMERS ||--o{ TICKETS : subject_of
    TICKETS ||--o{ TICKET_EVENTS : history
    TICKETS ||--o{ TICKET_NOTES : notes
    TICKETS ||--o{ REFUND_CASES : may_open
    CUSTOMERS ||--o{ REFUND_CASES : requests
    ORGANIZATIONS ||--o{ KNOWLEDGE_BASES : owns
    KNOWLEDGE_BASES ||--o{ KNOWLEDGE_SOURCES : sources
    KNOWLEDGE_BASES ||--o{ DOCUMENTS : contains
    DOCUMENTS ||--o{ DOCUMENT_CHUNKS : chunked_into
    DOCUMENT_CHUNKS ||--o{ DOCUMENT_CHUNKS : parent_of
    DOCUMENTS ||--o{ INGESTION_JOBS : processed_by
    ORGANIZATIONS ||--o{ AGENTS : owns
    AGENTS ||--o{ AGENT_VERSIONS : versions
    CONVERSATIONS ||--o{ POLICY_EVALUATIONS : judged_by
    CONVERSATIONS ||--o{ TOOL_EXECUTIONS : invokes
    ORGANIZATIONS ||--o{ POLICIES : governs
    ORGANIZATIONS ||--o{ CHANNELS : owns
    CHANNELS ||--o{ CHANNEL_ACCOUNTS : accounts
    CHANNEL_ACCOUNTS ||--o{ WEBHOOK_EVENTS : receives
    MESSAGES ||--o{ DELIVERIES : delivered_via
    ORGANIZATIONS ||--o{ INTEGRATIONS : connects
    ORGANIZATIONS ||--o{ AUDIT_EVENTS : audited_in
    ORGANIZATIONS ||--o{ USAGE_EVENTS : metered_by
    ORGANIZATIONS ||--o{ EVALUATION_DATASETS : owns
    EVALUATION_DATASETS ||--o{ EVALUATION_ITEMS : contains
    EVALUATION_DATASETS ||--o{ EVALUATION_RUNS : executed_as
    EVALUATION_RUNS ||--o{ EVALUATION_RESULTS : produces
    EVALUATION_ITEMS ||--o{ EVALUATION_RESULTS : scored_in
```

Conventions: UUID PKs; `organization_id` on every tenant table (indexed); append-only
audit/policy/event tables; Qdrant is a derived index keyed by `document_chunks.id`.
Full column-level design: [`../architecture/DATABASE_DESIGN.md`](../architecture/DATABASE_DESIGN.md).
