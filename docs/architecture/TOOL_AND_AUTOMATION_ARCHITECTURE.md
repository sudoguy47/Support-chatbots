# 6. Tool & Automation Architecture

Status: **D1–D7 approved 2026-12-30** · v1.0 incl. mandatory Trustworthy-AI requirements: Business Policy Engine (§6.3), risk levels (§6.1), verified-claims (§6.3.1), refund state machine (§6.3.2) · pending final architecture review

## 6.1 Tool registry — the only path to action

The LLM never executes code, SQL, or arbitrary HTTP. It may *request* tools from a registry.
Each registered tool is a typed Python callable (PydanticAI tool) with:

```python
ToolSpec(
  name, description,                 # shown to the model — treated as code, reviewed like code
  input_schema: type[BaseModel],     # strict validation, no free-form dicts
  output_schema: type[BaseModel],
  required_scopes: set[str],         # e.g. {"orders:read"}
  risk: LOW | MEDIUM | HIGH,            # action risk level (§6.1) — gates verification/approval
  read_only: bool,                      # READ tools are risk-LOW or MEDIUM-PII (see below)
  requires_customer_confirmation: bool,
  requires_human_approval: bool,     # policy-resolved per org (§6.3)
  timeout_s: float, max_retries: int,
  idempotency: REQUIRED | OPTIONAL (key field),
  handler: (ctx: ToolContext, args) -> result,
)
```

`ToolContext` carries the authenticated principal (org, workspace, customer or agent-user,
scopes granted to *this conversation/agent version*). Handlers receive org scope from
context, never from model-supplied arguments — a model-supplied `organization_id` is
rejected by schema design (not a field).

Tool catalogue (initial, all **our** implementations; tenant business APIs are bound at
configuration time as integration-backed handlers, never as raw URL passthrough):

READ: `search_knowledge` (RAG), `get_customer_profile`, `get_customer_orders`,
`get_order_status`, `get_ticket_status`, `get_product_information`,
`check_product_availability`, `check_payment_status`, `get_ticket`.
WRITE: `create_support_ticket`, `assign_support_ticket`, `add_internal_note`,
`update_customer_information`, `create_booking`, `schedule_follow_up`,
`send_email`, `send_whatsapp_message` (through ChannelPort + window rules),
`notify_support_team`, `generate_support_summary`, `trigger_workflow`.
HIGH_IMPACT: `request_refund`, `cancel_booking`, cancellations/account changes —
default `requires_human_approval=True` (§6.3), configurable only downward by org OWNER
with audit, and never below the platform floor for financial ops.

### 6.1.1 Action risk levels (normative — Trustworthy-AI §3.C)

| Level | Examples | Minimum controls before customer-facing effect |
|---|---|---|
| **LOW** | FAQ answers, business hours, product descriptions, general policy explanations (`search_knowledge`, `get_product_information` for public data) | citation/policy claim check (CONVERSATION step 9); no identity requirement |
| **MEDIUM** | Creating support tickets, updating non-sensitive preferences, booking *requests*, sending follow-up notifications, disclosing the customer's own order/ticket status (`get_order_status`, `check_payment_status`) | authenticated/channel-verified customer binding (§6.2.3); customer confirmation for writes; verified tool result before confirming completion |
| **HIGH** | Refunds, cancellations, payment changes, account modifications, financial commitments, sensitive-PII operations | **verified identity** (`auth_assurance ≥ VERIFIED`, step-up where policy says), policy permit, explicit authorization; human approval by default; verified tool result required before any customer confirmation (§6.3) |

Risk is assigned per tool *and* raised contextually by the policy engine (e.g. a
"preference update" touching a payout account is HIGH regardless of tool label). The
platform floor: HIGH-risk financial commitments can never be self-approved by the LLM,
the customer, or tenant config below OWNER-with-audit — and even then only with verified
identity + verified downstream result.

## 6.2 Permission model

1. **Agent enablement:** agent version lists allowed tools; only those are registered with
   the PydanticAI agent for a run (dynamic toolsets filtered by `prepare` hooks on deps —
   PydanticAI supports per-run toolset construction from `RunContext`).
2. **Principal scopes:** the conversation's principal (verified customer / agent-user /
   MCP caller) scopes are intersected with the tool's `required_scopes`. Missing scope →
   tool is not offered to the model at all (preferred) or denied at execution with reason.
3. **Customer binding:** customer-scoped tools force `customer_id = ctx.customer_id`;
   asking for another customer's order id returns "not found" (no existence oracle).
4. **Tenant business APIs:** per-integration credentials (encrypted), per-tool endpoint
   allowlists (method+path templates, no arbitrary URLs), response size/time caps,
   secrets never in model-visible output (redaction layer strips known secret shapes).

## 6.3 Business Policy Engine & approval gate (mandatory — Trustworthy-AI §3)

No consequential action or business-commitment statement reaches tools or the customer
except through this server-side pipeline. There is no LLM bypass: a model output that
skips or contradicts a policy decision is discarded/repaired by code, and the attempt is
recorded.

```
Customer request ─▶ Intent detection ─▶ Identity verification (auth_assurance)
  ─▶ Business policy check (policy_evaluations row) ─▶ Permission check (scopes, §6.2)
  ─▶ Approval requirement ─▶ Tool execution ─▶ Verified result ─▶ Customer response
```

Decision outcomes (typed, with `reason_code` + rule ids from a versioned `policies` row):
- `ALLOW` → execute (LOW, and MEDIUM with confirmation satisfied).
- `REQUIRE_CUSTOMER_CONFIRMATION` → channel prompt (interactive button where available,
  else explicit text); only an affirmative, turn-bound, unexpired reply proceeds.
- `REQUIRE_HUMAN_APPROVAL` → `tool_execution=PENDING_APPROVAL`, conversation
  `control=PAUSED` ("a specialist will confirm this"); inbox approve/reject/edit-args;
  Temporal `ApprovalWorkflow` resumes execution or records DENIED. Timeout (default 24 h)
  → DENIED + customer notification.
- `DENY_REFUSE` → polite refusal with next step (CONVERSATION §3.4.2); no tool runs.
- `ESCALATE_HANDOVER` → human takeover with handoff package (HANDOFF doc).

Policy inputs: action risk (§6.1.1), amount thresholds, `auth_assurance`
(ANONYMOUS < CHANNEL_VERIFIED < VERIFIED < MFA_VERIFIED), customer verification state,
retrieval/intent confidence, sentiment/escalation state, org policy version. Platform
floor rules are non-removable by tenant config. Every evaluation writes
`policy_evaluations` + `audit_events` in the same transaction wherever feasible.

### 6.3.1 Verified claims & forbidden commitments (Trustworthy-AI §3.A/§3.D)

The AI must **never independently promise or guarantee**: refund approval, refund amounts,
payment reversals, compensation, discounts, free products, account credits, or financial
settlements — unless the relevant business system has *verified* the action (tool result
in a terminal success state) **and** the active policy version permits that exact
commitment wording. A customer asking for a refund is evidence only of a *request*.
Claim provenance is enforced at CONVERSATION step 9: RETRIEVED (cited) → may state as
fact; TOOL_LIVE → may state as verified result; CUSTOMER_PROVIDED → attribute
("you mentioned…"); INFERENCE → hedge or omit, never present as verified. If external
transaction status cannot be verified, the correct behaviour is refuse-and-escalate,
not a plausible-sounding status.

### 6.3.2 Financial state machines — requested ≠ approved ≠ completed

`refund_cases.state` (§DATABASE §2.3): REQUESTED → ELIGIBILITY_CHECKING → ELIGIBLE |
NOT_ELIGIBLE → PENDING_APPROVAL → APPROVED | REJECTED → PROCESSING → COMPLETED | FAILED.
Transitions occur only on (a) verified tool results from the tenant's payment/order
system, or (b) recorded human decisions. The LLM may *report* the current verified state
("your refund request is pending approval; reference RF-1042") and may *initiate*
REQUESTED via `request_refund` (HIGH), but it cannot set ELIGIBLE/APPROVED/COMPLETED,
quote a verified amount before verification, or describe PROCESSING as money returned.
Same pattern for cancellations (CONFIRMED only from tool result) and payment disputes.

## 6.4 Execution guarantees

- **Timeouts** per tool (handler `asyncio.wait_for` + client timeouts); **retries** only
  for idempotent reads or writes with idempotency keys; side-effecting retries require the
  downstream key to be stable across attempts (`tool_execution.id` as the key).
- **Validation:** input schema → business validation (e.g. order belongs to customer,
  booking slot sane) → execute → output schema validation (unexpected fields stripped/logged).
- **Verified result before confirmation:** a write is reported to the customer as done
  only when the handler returns a schema-valid success **and**, for HIGH-risk/financial
  tools, the downstream state is re-read or the provider returns a terminal reference
  recorded on the execution/case row. HTTP 200 alone is not confirmation; ambiguous
  results → "being processed, we'll update you" + verification task, never a guess.
  Inconsistent tool data (two systems disagree) → handoff with both payloads attached.
- **Audit:** every attempt recorded (args redacted by default; HIGH_IMPACT args encrypted),
  latency, status, error class. Model-visible errors are sanitised summaries; full errors
  are agent-visible only.
- **Circuit breaking / bulkheads:** per-integration concurrency caps + failure budgets;
  a flapping tenant API degrades to "tool unavailable" answers, not cascading timeouts.

## 6.5 Automation (Temporal)

Workflows (all signal/query/update patterns per Temporal docs; entity workflows keyed by id):
- `IngestionWorkflow(documentId)` — activities: extract → normalise → chunk → embed → index →
  verify; progress via Query; retry policies per activity.
- `ConversationEntityWorkflow(conversationId)` — timers: inactivity follow-up, auto-close,
  CSW-aware proactive send opportunity, summarisation trigger. Signals: `MessageReceived`,
  `HumanTookControl`, `Resolved`, `ToolApprovalDecided`.
- `SlaWatchWorkflow(ticketId)` — first-response/resolution deadlines; signals at breach
  thresholds → notify/escalate activities.
- `ApprovalWorkflow(toolExecutionId)` — waits indefinitely (durable) for human decision
  signal or timeout timer.
- `EvalRunWorkflow(runId)`, `ScheduledFollowUpWorkflow`, `WebhookRetryWorkflow` (bounded).

Rule: Temporal holds **execution state**; Postgres rows above remain the business truth and
are reconciled from workflow Query/activity writes — a lost Temporal history never loses a ticket.

**Why Temporal, why not Celery/RQ:** durable waiting on humans/time, exactly-once-ish
activity semantics with visibility, and long-running ingestion with progress — Celery is
simpler and cheaper; if Phase-2 spike shows workflows are trivial queues, we simplify
(recorded as a revisit trigger in ADR-0001).
**Hosting (D1 approved, ADR-0001):** self-hosted Temporal in Docker Compose for
development; production stays Cloud-compatible (same SDK/namespaces-as-config, no
self-host-only features). Cloud reference pricing verified 2026-12-30: from $0 +
~$50/M actions + storage, 500 APS default namespace ⚠️ re-verify at go-live; self-hosted
is licence-free but carries ops burden (Temporal service + its DB at HA).

## 6.6 MCP server

Exposes the same registry as MCP tools (`search_knowledge, get_customer, get_order_status,
create_support_ticket, get_ticket, get_product_information, escalate_conversation`, …),
implemented with the official Python MCP SDK (v2 line) over **Streamable HTTP**:

- **Auth:** we are an OAuth 2.1 **resource server** (per MCP 2026-07-28 spec): validate
  bearer tokens issued by our authorization server (or a configured external IdP), publish
  Protected Resource Metadata (RFC 9728), 401 + `WWW-Authenticate` with `resource_metadata`
  and required scopes; `tools/list` varies **by granted scopes** (spec-allowed: credentials
  are per-request), never by connection state.
- **Authz:** same scope/risk/approval machinery as §6.2–6.3 — MCP gets no bypass. HIGH_IMPACT
  via MCP still hits the approval gate.
- **Org isolation:** org from token claims, injected server-side; cross-org ids → not-found.
- **Audit/tracing:** every `tools/call` → `tool_executions` + OTel span; structured I/O only.
- **Version risk:** MCP spec is actively evolving (2026-07-28 revision hardens auth:
  RFC 9207 `iss` validation, CIMD over DCR). We pin the SDK, run its conformance-style
  tests in CI, and isolate spec churn behind our `mcp` module boundary.

## 6.7 Failure semantics the customer sees

Tool failures are surfaced honestly ("I couldn't complete that — reference T-1042, a
specialist has the details") and converted to a ticket task; the model is never shown raw
stack traces or provider payloads to paraphrase.
