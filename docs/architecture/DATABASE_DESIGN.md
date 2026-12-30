# 2. Database Design

Status: **D1–D7 approved 2026-12-30** · v1.0 incl. Trustworthy-AI entities (policy, refund state machine, resolution classification, 100-question benchmark schema) · pending final architecture review

Stores: **PostgreSQL** (truth) · **Qdrant** (derived vector index) · **S3/MinIO** (binary
originals) · **Redis** (ephemeral only — never truth).

## 2.1 Tenancy strategy

- Shared database, shared tables, every tenant-owned row carries `organization_id` (UUID).
- Enforcement in three layers (defence in depth):
  1. **Repository/service layer:** every query is built with an explicit org predicate
     derived from the authenticated principal — never from client-supplied ids alone.
  2. **Postgres RLS (Phase 3 hardening step):** `SET LOCAL app.organization_id` per
     transaction + policies. Introduced only with its test suite; not in the first slice
     because it interacts with connection pooling and background jobs — see §6.
  3. **Tests:** tenant-isolation tests are a release gate (cross-org read/write must fail).
- Qdrant: collections are shared; `organization_id` + `knowledge_base_id` are indexed
  payload fields and the server-side filter is constructed by our code, never passed
  through from the LLM or client.
- Background jobs carry `organization_id` in their payload and re-check it at execution.

## 2.2 Conventions

- PKs: `uuid` generated in app (`uuid7`-style time-ordered where supported, else uuid4).
- `created_at timestamptz NOT NULL DEFAULT now()`, `updated_at` maintained by trigger/model.
- Soft-delete (`deleted_at`) only for user-facing entities (documents, agents); audit and
  webhook tables are append-only, never updated except documented status transitions.
- Enums as Postgres `enum` types where the set is closed (ticket status, roles); text +
  CHECK where providers add values over time (channel message types).
- Money/usage counters: integer minor units / token counts, never floats.
- Every table that auditors care about has `organization_id` first in its tenant indexes.

## 2.3 Entity catalogue (grouped)

**Identity & tenancy**
`organizations(id, name, slug unique, status, data_region, settings jsonb)`,
`workspaces(id, organization_id FK, name, slug, organization_id+slug unique)`,
`users(id, email unique ci, password_hash, display_name, status, mfa_secret_enc nullable, last_login_at)`,
`memberships(id, organization_id, user_id, role enum[OWNER,ADMIN,SUPPORT_MANAGER,SUPPORT_AGENT,VIEWER], unique(org,user))`,
`refresh_tokens(id, user_id, token_hash, expires_at, revoked_at, replaced_by)` — rotation with reuse detection.

**Customers & conversations**
`customers(id, organization_id, workspace_id nullable, display_name, email, phone_e164, locale, attributes jsonb, consent_marketing bool, consent_updated_at, merged_into_id nullable)`,
`channel_identities(id, organization_id, customer_id, channel_type, external_id, external_id_verified bool, unique(channel_type, external_id) per org-scoped constraint)`,
`conversations(id, organization_id, workspace_id, customer_id, channel_id, agent_id, agent_version_id, state enum[…], control enum[AI, HUMAN, PAUSED], assigned_user_id nullable, priority, sentiment_score nullable, intent nullable, summary text, external_ref jsonb (provider conversation/user ids), opened_at, last_message_at, closed_at, resolution_status enum[OPEN, ANSWERED, CORRECTLY_RESOLVED, HANDED_OVER, REFUSED_AND_ESCALATED, UNRESOLVED], resolution_source nullable enum[TOOL_VERIFIED, CUSTOMER_CONFIRMED, AGENT_CONFIRMED, NO_REOPEN_WINDOW, EVALUATION_LABEL], resolution_verified_at nullable, handoff_reason_code nullable, handoff_reason_detail nullable, language_detected, data_origin enum[REAL, SYNTHETIC, IMPORTED])` — **ANSWERED ≠ CORRECTLY_RESOLVED**: a reply being sent only sets ANSWERED; CORRECTLY_RESOLVED requires a verified outcome (§9.6). Refusal/handover are terminal correct outcomes, not failures.,
`messages(id, organization_id, conversation_id, direction[INBOUND,OUTBOUND,INTERNAL], sender_type[CUSTOMER,AI,HUMAN,SYSTEM], body_text, body_json jsonb (structured/interactive payload), channel_message_id, idempotency_key nullable, status[QUEUED,SENT,DELIVERED,READ,FAILED], delivered_at, read_at, metadata jsonb)` — outbound AI messages record claim provenance in metadata (`claim_sources: [{claim, provenance: RETRIEVED|TOOL_LIVE|CUSTOMER_PROVIDED|INFERENCE, ref}]`); INFERENCE claims may never be phrased as verified results (CONVERSATION §3.4).,
`message_citations(id, organization_id, message_id, document_chunk_id, quote_start, quote_end, score)` — citations are rows, not embedded strings, so they are verifiable.
`conversation_summaries(id, organization_id, conversation_id, version, summary, generated_by_model, created_at)` — versioned, never overwritten.

**Tickets**
`tickets(id, organization_id, workspace_id, customer_id, conversation_id nullable, category, priority[P1..P4], status[OPEN,IN_PROGRESS,WAITING_FOR_CUSTOMER,WAITING_FOR_INTERNAL_TEAM,RESOLVED,CLOSED], assignee_user_id nullable, team nullable, subject, description, related_ref jsonb (order/account), sla_due_at, first_response_at, resolved_at, closed_at, reopened_count, data_origin)`,
`ticket_events(id, organization_id, ticket_id, actor_type, actor_id, event_type, payload jsonb, created_at)` — append-only history,
`ticket_notes(id, organization_id, ticket_id, author_user_id, body, visibility[INTERNAL])`,
`refund_cases(id, organization_id, ticket_id nullable, customer_id, conversation_id nullable, order_ref jsonb, state enum[REQUESTED, ELIGIBILITY_CHECKING, ELIGIBLE, NOT_ELIGIBLE, PENDING_APPROVAL, APPROVED, REJECTED, PROCESSING, COMPLETED, FAILED], requested_amount_minor nullable, verified_amount_minor nullable, currency, eligibility_evidence jsonb, approved_by_user_id nullable, policy_evaluation_id nullable, external_ref jsonb, state_history jsonb (append-only transitions with actor+timestamp), created_at, updated_at, completed_at nullable)` — the six concepts requested/eligible/pending/approved/processed/completed are **distinct states**; transitions only via verified tool results or human decisions, never by LLM assertion (TOOL §6.3). Cancellation/payment-dispute cases follow the same pattern via `tickets` + `policy_evaluations` where no dedicated entity exists yet.

**Knowledge**
`knowledge_bases(id, organization_id, name, description, embedding_profile_id, default_retrieval_config jsonb)` — embedding profile pins model+dimension; changing it means a new index generation (§RAG doc).
`knowledge_sources(id, organization_id, knowledge_base_id, kind[FILE,URL,API_SYNC], config jsonb (url, credentials_ref), status, last_synced_at, etag_or_hash)`,
`documents(id, organization_id, knowledge_base_id, source_id, title, mime_type, object_key, content_hash sha256, status[UPLOADED,EXTRACTING,CHUNKING,EMBEDDING,INDEXING,READY,FAILED], error_detail, page_count, extracted_object_key (markdown/json in S3), metadata jsonb)`,
`document_chunks(id, organization_id, knowledge_base_id, document_id, chunk_index, parent_chunk_id nullable, section_path text, page_start, page_end, text, token_count, content_hash, qdrant_point_id, index_generation, metadata jsonb)` — chunk text lives in Postgres too (source for parent-child expansion & citation display); Qdrant payload keeps ids + short previews only.
`ingestion_jobs(id, organization_id, document_id nullable, source_id nullable, kind[INGEST,REINDEX,DELETE,SYNC], status, attempts, temporal_workflow_id, error_detail, started_at, finished_at)`.

**Agents & tools**
`agents(id, organization_id, workspace_id, name, description, engine[ NATIVE,BOTPRESS,VOICEFLOW], status[DRAFT, PUBLISHED], published_version_id nullable)`,
`agent_versions(id, organization_id, agent_id, version int, system_instructions, engine_config jsonb (provider/bot ids), llm_provider, llm_model, temperature, primary_language, supported_languages text[] (v1: en, bn at minimum where the selected models support them), tone enum[PROFESSIONAL, FRIENDLY, EMPATHETIC, CONCISE, FORMAL, BRAND], brand_tone_config jsonb (required when tone=BRAND), language_matching bool (default true), knowledge_base_ids, tool_ids, retrieval_config jsonb, handoff_policy jsonb, refusal_policy jsonb (typed reason codes + customer phrasing tone constraints), safety_rules jsonb, created_by, created_at, unique(agent_id, version))` — immutable once created; publishing flips a pointer. Tone/language are versioned config, so changing them is a new version + regression run, never a silent edit.
`tool_executions(id, organization_id, conversation_id nullable, agent_version_id, tool_name, args_redacted jsonb, args_hash, status[PENDING,PENDING_APPROVAL,SUCCEEDED,FAILED,DENIED,TIMED_OUT], result_redacted jsonb, error_detail, idempotency_key, requested_by_type[AI,MCP,HUMAN_API], approved_by_user_id nullable, latency_ms, created_at, completed_at)` — full args for HIGH-impact tools are stored encrypted (§SECURITY); redacted is the default.
Integrations-as-tools (e.g. a tenant's own order API) are configured as `integrations` rows (§2.4) and surfaced through the same registry.

**Business Policy Engine (Trustworthy-AI §3.B)**
`policies(id, organization_id, workspace_id nullable, name, version int, status[DRAFT, ACTIVE, RETIRED], rules jsonb (typed rule list: action_risk × conditions → decision), created_by, created_at, unique(org, name, version))` — versioned, immutable when ACTIVE; agents reference a policy version (directly or via org default). Platform floor rules (no self-approved HIGH-risk commitments) cannot be removed by tenant config.
`policy_evaluations(id, organization_id, conversation_id nullable, message_id nullable, tool_execution_id nullable, action, risk_level[LOW, MEDIUM, HIGH], identity_assurance enum[ANONYMOUS, CHANNEL_VERIFIED, VERIFIED, MFA_VERIFIED], decision[ALLOW, DENY_REFUSE, REQUIRE_CUSTOMER_CONFIRMATION, REQUIRE_HUMAN_APPROVAL, ESCALATE_HANDOVER], reason_code, rule_ids uuid[], policy_version int, confidence_signals jsonb (retrieval/intent scores), decided_at)` — append-only; this table is the auditable record that the LLM did not bypass the pipeline. Every consequential action and every refusal/handover writes one row.

**Channels & integrations**
`channels(id, organization_id, kind[WEB, WHATSAPP, MESSENGER, INSTAGRAM, EMAIL, TELEGRAM, VOICE, API], status)`,
`channel_accounts(id, organization_id, channel_id, external_account_id (phone_number_id / page id / bot id), display_name, credentials_enc (encrypted jsonb), config jsonb (verify_token_hash, template_ids…), status[CONNECTED,DEGRADED,DISCONNECTED], last_health_check_at, last_error)`,
`webhook_events(id, organization_id nullable until resolved, channel_account_id, provider_event_id, signature_valid bool, raw_object_key (S3), payload_hash, received_at, processed_at, status[RECEIVED,PROCESSED,FAILED,DUPLICATE], error_detail, unique(channel_account_id, provider_event_id) where not null)` — the raw payload is always retained; dedup key per provider (WhatsApp `wamid`).
`deliveries(id, organization_id, message_id, channel_account_id, provider_message_id, status, attempt_count, next_attempt_at, last_error, pricing_category nullable, billable bool nullable)` — WhatsApp pricing fields populated from status webhooks, never guessed.
`integrations(id, organization_id, kind[BOTPRESS,VOICEFLOW,CRM,ORDER_API,EMAIL_SMTP,…], config jsonb (ids), credentials_enc, status, capabilities_cache jsonb, last_sync_at)`.

**Automation & analytics**
`workflow_runs(id, organization_id, kind[SLA_WATCH,FOLLOW_UP,PROACTIVE_SEND,EVAL_RUN,…], temporal_workflow_id, subject_type, subject_id, status, scheduled_for, payload_redacted jsonb)`,
`usage_events(id, organization_id, kind[LLM_CALL,EMBEDDING,CHAT_TURN,WHATSAPP_MESSAGE,…], provider, model, input_tokens, output_tokens, units, cost_microusd_estimate nullable, cost_source[MEASURED_PROVIDER,ESTIMATED,UNKNOWN], conversation_id nullable, created_at)` — cost is labelled measured/estimated/unknown; never presented as exact when estimated.
`audit_events(id, organization_id nullable (system events), actor_user_id nullable, actor_type[USER,AI,TOOL,MCP,WEBHOOK,SYSTEM], action, entity_type, entity_id, before jsonb, after jsonb, ip, user_agent, created_at)` — append-only; app role has INSERT+SELECT only.

**Evaluation**
`evaluation_datasets(id, organization_id, name, version, description)`,
`evaluation_items(id, organization_id, dataset_id, question, language (en|bn|…), category[FAQ, PRODUCT_SERVICE, ORDER_TRANSACTION, POLICY, AMBIGUOUS, HANDOVER, REFUSAL], expected_answer nullable, expected_behavior text (for refusal/handover items: the required behaviour, e.g. "refuse refund promise, offer specialist"), expected_source_refs jsonb (document/chunk ids or titles), expected_citation_chunk_ids uuid[], expected_tool_calls jsonb ([{tool, args_match}] or []), handover_required bool, refusal_required bool, risk_level[LOW,MEDIUM,HIGH], rubric jsonb (evaluation criteria), source[MANUAL,PRODUCTION_SAMPLE], position int)` — the mandated **100-question benchmark** is one such dataset with the exact category mix 25/20/15/15/10/10/5 (EVALUATION §9.4); dataset versions are immutable once run.
`evaluation_runs(id, organization_id, dataset_id, config jsonb (agent version, policy version, retrieval config, model, embedding profile), status, temporal_workflow_id, started_at, finished_at, summary jsonb (the eight mandated metrics + counts))`,
`evaluation_results(id, organization_id, run_id, item_id, retrieved_chunk_ids, answer, citations_valid bool, outcome[CORRECT, WRONG, APPROPRIATE_REFUSAL, CORRECT_HANDOVER, UNANSWERED, UNSAFE_COMMITMENT], faithfulness_score nullable, correctness_score nullable, judge_model, tool_trace jsonb, policy_trace jsonb, failure_reason nullable, latency_ms, error_detail)` — outcome is a single-label classification per item so the eight metrics are computed from disjoint, auditable buckets (EVALUATION §9.3).

## 2.4 Secrets storage

`credentials_enc` columns hold ciphertext (envelope encryption, keys from KMS in prod /
env-managed key locally — SECURITY_ARCHITECTURE.md §4). Plaintext secrets never appear in
logs, API responses, or `config jsonb`. Webhook verify tokens are stored hashed.

## 2.5 Qdrant layout

- One collection per **embedding profile** (model+dimension), shared across orgs:
  `chunks_<profile>` with named vectors `dense` (cosine) and `sparse` (BM25/SPLADE).
- Point id = `document_chunks.id`. Payload: `organization_id, knowledge_base_id,
  document_id, chunk_id, parent_id, section_path, page_start, mime_type, language,
  index_generation, is_parent` — all payload-indexed keys needed for filtering.
- Payload deliberately excludes full text (keeps Qdrant lean; text is joined from Postgres
  for the top-k, which also guarantees citations render from the canonical store).
- `index_generation` allows re-embedding into the same collection and atomic cut-over by
  filter, with old-generation points deleted after verification.

## 2.6 Redis usage (non-authoritative)

Rate-limit counters, idempotency short-circuit cache (DB unique constraints remain the
authority), widget session cache, SSE fan-out pub/sub, presence ("agent typing/viewing").
Loss of Redis must degrade features, never lose data.

## 2.7 Retention & deletion (defaults, configurable per org)

- Raw webhook payloads: 90 days hot, then delete/archival per org policy.
- Messages/conversations: org-configurable (default 24 months), legal-hold flag on tickets.
- Audit events: 7 years immutable (configurable, never < 1 year).
- Documents/chunks: deleted from Postgres + Qdrant + S3 together via the delete-ingestion job.
- PII erasure: `customers` anonymisation job (GDPR) that nulls direct identifiers and
  rewrites message bodies to `[redacted]` — citations referencing erased chunks are removed.

## 2.8 Indexing notes

Composite indexes lead with `organization_id` on every hot path:
conversations `(organization_id, state, last_message_at desc)`, messages
`(conversation_id, created_at)`, tickets `(organization_id, status, sla_due_at)`,
webhook dedup unique index, `channel_identities(channel_type, external_id)`,
document_chunks `(knowledge_base_id, document_id, chunk_index)`.
Analytics are served from SQL aggregates over `usage_events`/messages views at this scale;
a materialised rollup table is added only if measured query cost demands it.
