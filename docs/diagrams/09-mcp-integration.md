# 9 — MCP Integration (CURRENT, `app/mcp_server.py`)

```mermaid
sequenceDiagram
    autonumber
    participant EXT as External MCP client
    participant MW as JWT middleware
    participant MCP as MCP server :8001
    participant SVC as Platform services
    participant DB as Postgres / Qdrant

    EXT->>MW: POST /mcp (Streamable HTTP)<br/>Authorization: Bearer <platform JWT>
    MW->>MW: verify signature/expiry/type=access<br/>extract org claim → ContextVar (per-request)
    alt missing/invalid token
        MW-->>EXT: 401 (no tool executed)
    else valid
        EXT->>MCP: tools/list
        MCP-->>EXT: org-scoped tools<br/>(search_knowledge, get_ticket,<br/>create_support_ticket, get_order_status,<br/>escalate_conversation)
        EXT->>MCP: tools/call create_support_ticket
        MCP->>SVC: create ticket (MCP-attributed audit)
        SVC->>DB: ticket + tool_execution row
        SVC-->>EXT: {created, ticket_id}
        EXT->>MCP: tools/call get_order_status
        MCP-->>EXT: {available:false, reason:<br/>"no order integration configured"}<br/>(never fabricated)
    end
    Note over MCP,DB: cross-org ids return not-found;<br/>HIGH-risk tools remain approval-gated server-side
```

Authorization detail: organization is taken **only** from verified token claims
(`_org_var` context variable, reset per request). `MCP_AUTH_DISABLED=1` exists for local
development only and must never be set in production.
