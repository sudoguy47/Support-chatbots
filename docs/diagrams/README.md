# Architecture Diagrams

Editable Mermaid sources, drawn from the actual code paths (not aspirational architecture).
Solid arrows = implemented today. Dashed arrows = designed/planned (labelled **[PLANNED]**).
Decision branches, error paths, authorization boundaries, and human-intervention points are
shown explicitly.

| # | Diagram | Source of truth in code |
|---|---|---|
| 1 | [High-Level System Architecture](./01-system-architecture.md) | `docker-compose.yml`, `apps/api/app/main.py` |
| 2 | [Document Ingestion Pipeline](./02-ingestion-pipeline.md) | `services/knowledge.py`, `domain/extraction.py`, `domain/chunking.py` |
| 3 | [Hybrid RAG Retrieval Pipeline](./03-rag-retrieval.md) | `domain/retrieval.py`, `domain/embeddings.py` |
| 4 | [Customer Conversation Lifecycle](./04-conversation-lifecycle.md) | `db/models.py` Conversation, `services/chat.py` |
| 5 | [AI Agent Execution Workflow](./05-agent-execution.md) | `services/chat.py`, `domain/policy.py` |
| 6 | [Refund Approval State Machine](./06-refund-state-machine.md) | `routes/tickets.py` REFUND_TRANSITIONS, `routes/tools.py` |
| 7 | [Human Handover Sequence](./07-human-handover-sequence.md) | `services/chat.py`, `routes/conversations.py` |
| 8 | [Multi-Tenant Security Architecture](./08-multitenant-security.md) | `core/deps.py`, `core/security.py`, `domain/retrieval.py` filters |
| 9 | [MCP Integration](./09-mcp-integration.md) | `app/mcp_server.py` |
| 10 | [WhatsApp Webhook Flow](./10-whatsapp-webhook-flow.md) | `routes/channels.py`, `domain/whatsapp.py` |
| 11 | [Temporal Workflow Architecture](./11-temporal-architecture.md) | `app/worker.py` |
| 12 | [Database ERD](./12-database-erd.md) | `db/models.py` |
| 13 | [Deployment Architecture](./13-deployment-architecture.md) | `docker-compose.yml` |
| 14 | [Evaluation Pipeline](./14-evaluation-pipeline.md) | `routes/evaluation.py`, `datasets/evaluation/` |

## Motion Graphics & Interactive Pipeline Explainers

| Format | Asset | Purpose |
|---|---|---|
| Animated SVG | [Conversation Turn & Tool Execution Pipeline](../../assets/animations/turn-execution-pipeline.svg) | Policy-gated turn lifecycle (`ALLOW`, `REQUIRE_HUMAN_APPROVAL`, `ESCALATE_HANDOVER`, `DENY_REFUSE`) |
| Animated SVG | [Knowledge Ingestion & Hybrid RRF Pipeline](../../assets/animations/rag-ingestion-retrieval-pipeline.svg) | Dual-lane write/read flow across PostgreSQL 17 and Qdrant `chunks_v1` |
| Interactive HTML | [Interactive Motion Pipeline Explainer](../architecture/motion-pipeline.html) | Offline step-by-step walkthrough with play/pause, keyboard shortcuts, and DB payload inspector |

