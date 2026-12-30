# 8 — Multi-Tenant Security Architecture (CURRENT)

```mermaid
flowchart TD
    subgraph perimeter["Trust boundary"]
        REQ["Request (any client)"] --> TOK{"Bearer token valid?"}
        TOK -->|JWT access 15m / widget / MCP bearer| CLAIMS["Claims → Principal<br/>user_id · org · roles · assurance<br/>core/deps.py — org NEVER from body"]
        TOK -->|refresh flow| ROT{"Rotation + reuse detection<br/>hash-only storage, family revoke"}
    end
    CLAIMS --> RBAC{"RBAC rank check<br/>VIEWER<AGENT<MANAGER<ADMIN<OWNER"}
    RBAC -->|deny| D403["403 — no data touched"]
    RBAC -->|allow| SVC["Service layer<br/>every query org-scoped"]
    SVC --> PGQ["Postgres queries<br/>organization_id = principal.org"]
    SVC --> VECF["Qdrant filter built server-side<br/>org_id + knowledge_base_id[]<br/>(hydration re-checks org)"]
    SVC --> TOOLG{"Tool gate:<br/>agent allowlist ∩ scopes<br/>+ customer binding forced"}
    TOOLG -->|HIGH| POLG["Policy: identity assurance<br/>+ human approval + verified result"]
    TOOLG -->|LOW/MED| EXEC["Execute + audit<br/>(tool_executions, redacted args)"]
    POLG --> EXEC
    SVC -.->|"RLS defense-in-depth [PLANNED Phase 3+]"| RLS["Postgres row-level security"]
    SVC -.->|"VIEWER PII masking [PLANNED]"| MASK["Response masking layer"]
```

Secrets: channel/integration credentials envelope-encrypted (`credentials_enc`);
webhook verify tokens migrated into encrypted credentials; `.env` required for
`JWT_SECRET` (fail-fast outside dev). Residual gaps are tracked in
`docs/security/audit-2026-12-30.md`.
