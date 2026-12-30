# API Reference (summary)

The authoritative, always-current contract is the OpenAPI document served by the API
itself: `GET /openapi.json` and Swagger UI at `/docs`. This page is the human map.

## Authentication

- **Users/agents:** `Authorization: Bearer <access JWT>` (15 min) + rotating refresh
  tokens (`POST /auth/refresh`, reuse of a rotated token revokes the session family).
- **Widget:** `POST /widget/token {agent_id, widget_key?}` → scoped widget JWT (anonymous assurance).
- **MCP:** same user JWTs against the MCP server (`/mcp`); org comes from claims.
- Errors: typed JSON `{"detail": ...}`; cross-tenant ids return **404** (no existence oracle).

## Endpoint groups (56 routes)

| Group | Paths | Notes |
|---|---|---|
| Auth | `POST /auth/register|login|refresh`, `GET /auth/me` | registration creates org+workspace+OWNER |
| Organization | `GET /org`, `/org/workspaces`, `/org/members*` | ADMIN+ for invites/role changes |
| Agents | `POST/GET /agents`, `/{id}/versions`, `/{id}/publish` | versions immutable; publish returns one-time widget key |
| Knowledge | `/knowledge/bases*`, `/documents/*`, `POST /knowledge/playground` | upload sniffing + size caps; playground = production retrieval path |
| Conversations | `/conversations*`, `/widget/*`, human-message/takeover/resume-ai/resolve | AI silence under HUMAN control enforced server-side |
| Tickets | `/tickets*`, `/refund-cases*` | refund transitions SUPPORT_MANAGER+, forward-only map |
| Tools | `GET /tools/catalogue|executions`, `POST /tools/executions/{id}/decision` | HIGH-risk approval gate |
| Channels | `POST/GET /channels`, `GET /webhooks/whatsapp`, `POST /webhooks/whatsapp`, diagnostics | HMAC fail-closed; see diagrams/10 |
| Analytics | `GET /analytics/summary` | answered ≠ correctly-resolved; synthetic labelled separately |
| Evaluation | `POST /evaluation/benchmark/import`, `/{dataset}/runs`, `GET /runs/{id}` | ADMIN; safety gate UNSAFE_COMMITMENT=0 |
| Audit | `GET /audit` | ADMIN+ |
| System | `GET /health` | liveness + configured providers (no secrets) |

## Request/response conventions

Pydantic v2 schemas at every boundary (separate input/output models); org ids are never
accepted from bodies for authorization (principal claims win); idempotency keys on widget
messages and provider message ids on webhooks; rate limits on `/auth/*` and `/widget/token`.
