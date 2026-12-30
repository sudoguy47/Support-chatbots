# 3. Conversation Lifecycle

Status: **D1–D7 approved 2026-12-30** · v1.0 incl. Trustworthy-AI requirements (tone/language §3.12, policy gate in pipeline, answered-vs-resolved) · pending final architecture review

## 3.1 The canonical event

Every channel adapter must produce this shape (Pydantic model `InboundEvent`); nothing
channel-specific passes this boundary:

```python
InboundEvent(
  organization_id, workspace_id, channel_account_id, channel_kind,
  customer_external_id,          # channel-scoped id (wa_id, PSID, telegram id…)
  provider_message_id,           # wamid / telegram update id… (idempotency)
  type,                          # TEXT | IMAGE | AUDIO | DOCUMENT | INTERACTIVE_REPLY | STATUS | SYSTEM
  text,                          # normalised text, may be "" for media-only
  attachments[],                 # {mime, url_ref/provider_id, filename, caption}
  reply_to_provider_id,          # quoted message / button payload context
  language_hint,                 # from channel metadata if present
  occurred_at, received_at,
  raw_webhook_event_id,          # FK to webhook_events row
)
```

Media is downloaded server-side (provider media endpoints require our token) into S3 and
referenced by object key — provider URLs are never stored as long-lived references.

## 3.2 Identity resolution & merging

1. Look up `channel_identities (channel_kind, external_id)` → customer.
2. Not found → create customer + identity (display name from channel profile if provided).
3. Web widget: identity starts as anonymous device/session id; when the customer provides
   email/phone or authenticates, **merge**: re-point identities and conversations to the
   canonical customer, keep an audit event, record `merged_into_id`. Merges never delete
   history.
4. Phone/email matching across channels proposes a merge for a human to confirm (auto-merge
   on exact verified identifier only — e.g. authenticated web login).

Conversations are created **per channel identity + agent** by default. Cross-channel
continuation ("continue on WhatsApp") links conversations via the canonical customer and
injects a system summary message; it does not silently fuse transcripts.

## 3.3 Conversation states

```
NEW ──first AI/human reply──▶ ACTIVE ──verified resolution──▶ AI_RESOLVED ──timeout──▶ CLOSED
 │                            │  │                          ▲  │
 │                            │  └──customer replies again──┘  └──reopen──▶ ACTIVE
 ├──▶ WAITING_FOR_CUSTOMER    │
 └──(human takes over)──▶ HUMAN_ACTIVE ──human resolves──▶ RESOLVED ──▶ CLOSED
                              │
                              └──human releases──▶ ACTIVE (AI resumes, see HANDOFF §3)
```

Orthogonal axes (stored separately so they compose):
- `state` (lifecycle above), `control` ∈ {AI, HUMAN, PAUSED} — who may send next,
- `priority` (P1–P4), `assigned_user_id`, `sentiment`/`urgency` signals (advisory only).

Invalid transitions are rejected by the service layer and unit-tested (transition table is
the test oracle). `PAUSED` = neither AI nor human auto-replies (e.g. waiting on a tool
approval or webhook retry); customers still see a holding message per policy.

## 3.4 Turn processing pipeline (native engine)

```
1. Ingest      persist InboundEvent (idempotent on provider_message_id);
               duplicate → return stored outcome, do no work.
2. Resolve     customer, conversation, control state.
3. Guard       if control=HUMAN → persist only (+notify assignee), STOP.
               if control=PAUSED → persist, schedule re-evaluation, STOP.
4. Classify    structured intent + sentiment + entities + language (PydanticAI output model).
               Low confidence / sensitive intent → handoff policy check (HANDOFF doc).
5. Retrieve    RAG search (if agent has KBs) → chunks + scores (RAG doc §4); conflicting or
               outdated top sources are flagged here, not silently resolved (§3.4.1).
6. Compose     PydanticAI run with deps {org ctx, customer ctx, allowed toolsets,
               retrieved context untrusted-data framing, agent tone/language config (§3.12)}
               → draft answer + tool requests. The draft is *proposed* output only.
7. Policy      **Business Policy Engine** (TOOL §6.3): intent → identity verification →
               policy check → permission check → approval requirement. Every consequential
               action/claim writes a `policy_evaluations` row. DENY_REFUSE / ESCALATE
               decisions short-circuit to §3.4.2 refusal/handover — tools never run.
8. Tools       each permitted call via tool registry (permission, approval gate, timeout,
               audit); **customers are told an action succeeded only from its verified
               tool result** (step 9), never from the request or the draft.
9. Validate    citation check (RAG §4.7); claim-provenance check (every factual claim maps to
               RETRIEVED / TOOL_LIVE / CUSTOMER_PROVIDED — INFERENCE claims are rephrased as
               uncertain or removed); commitment check (no refund/compensation/discount/
               credit promise without verified state + permitting policy, TOOL §6.3); if
               validation fails → regenerate once, then clarify/handoff/refuse.
10. Deliver    persist message (with citations, tool refs, claim provenance), send via ChannelPort,
               record delivery attempts; streaming (web) flushes tokens with a
               "checking sources" affordance until validation passes — see §3.7.
11. Learn      update summary (async activity), usage events, analytics, Phoenix trace;
               resolution classification (§3.13) updated only from verified outcomes.
```

Steps are functions in the conversation service; the Temporal `ConversationWorkflow` is
**not** used per-turn (latency), but a per-conversation *entity workflow* (signal-with-start
on first message) owns timers: inactivity follow-up, CSW-expiry proactive logic, SLA
watchdog, auto-close. It receives Signals from steps 3/10 instead of polling the DB.

### 3.4.1 Conflicting or outdated evidence

Retrieval surfaces a conflict flag when top-ranked chunks disagree on a factual/policy
point, or the only supporting source is past its effective date. The AI must not silently
pick one: it states that sources conflict/are outdated in plain language, and either asks
a clarifying question (if the customer can disambiguate) or refuses-and-escalates (§3.4.2)
with both sources attached to the handoff package. Date-aware ranking (preferring
in-date sources) is a retrieval config, never a licence to hide a known conflict.

### 3.4.2 Refusal behaviour (normative)

Refuse-and-escalate when: no reliable supporting information; request outside authorized
scope; identity unverifiable for a protected action; unauthorized refund/account change
requested; policy requires human approval; sources conflict/outdated (§3.4.1); external
transaction status cannot be verified. A refusal is polite, brief, warm, and offers the
next step (specialist/ticket) — e.g. *"I don't want to give you incorrect information about
your refund. Let me connect you with our support team so they can verify your case."*
Never fabricate an explanation to hide missing knowledge or a failed tool. Refusals carry
typed `reason_code`s, are stored as `resolution_status=REFUSED_AND_ESCALATED` (a correct
outcome, EVALUATION §9.3), and are always accompanied by a handoff/ticket path — the
customer is never simply dropped.

## 3.5 Concurrency & ordering

- Per-conversation serialisation: a Postgres advisory lock (`pg_try_advisory_xact_lock`
  on conversation id hash) or a Temporal signal queue — chosen in implementation testing;
  the invariant is *one turn at a time per conversation*, messages still persist in
  arrival order with a per-conversation `sequence_no`.
- Rapid-fire customer messages: debounce window (default 1.5 s, configurable) coalesces
  bursts into one turn; each message is still stored individually and cited replies
  reference the coalesced set. WhatsApp typing/presence indicators where the API allows.
- Long tool calls: intermediate "still working" message (channel policy) instead of silence.

## 3.6 Message statuses & delivery

Outbound: `QUEUED → SENT → DELIVERED → READ`, any → `FAILED` (with `deliveries` attempts,
exponential backoff, max attempts from policy; final failure raises a ticket task + audit).
Inbound statuses (WhatsApp `sent/delivered/read/failed`) update the matching provider id.
Read receipts are **signals**, never used as proof of resolution.

## 3.7 Streaming contract (website widget)

SSE stream emits `token` events only after the draft passes a *pre-flight* citation
existence check (every cited chunk id exists in retrieved set); full faithfulness
validation completes the message. If final validation fails, the widget replaces the
streamed text with the validated fallback ("Let me check with a specialist…" + handoff or
clarification). This is the honest trade-off: true post-hoc validation cannot precede
streaming, so we never present unvalidated text as final. Non-web channels always send
only the validated final text.

## 3.8 Summaries & context assembly

- Rolling summary regenerated (async, versioned rows) when token budget requires; the
  prompt context = summary + last N messages (N by token budget, not a fixed count) +
  open ticket facts. Summary is labelled to the model as *derived, possibly stale*.
- Customer-facing history (widget/WhatsApp) always shows verbatim messages, never the summary.

## 3.9 Closure & reopen

- AI_RESOLVED (`resolution_status=CORRECTLY_RESOLVED`, §3.13) → CLOSED after inactivity timeout (default 24 h, per org/channel). Merely ANSWERED conversations do not auto-close as resolved.
- New inbound on CLOSED conversation → reopen as ACTIVE with a system note; ticket linkage
  preserved. Repeat-contact within 72 h flags `reopened` for analytics (a real measured signal).

## 3.10 Failure modes (must all be handled, all tested)

| Failure | Behaviour |
|---|---|
| Duplicate webhook | dedup on provider id, no second turn |
| Provider LLM down/timeout | retry once with backoff → apology + offer human / create ticket per policy; never fabricate |
| RAG returns nothing | say so plainly, ask clarifying question or offer handoff (no invention) |
| Tool execution fails | tell customer the action didn't complete; offer ticket/handoff; audit |
| Channel send fails | delivery retry policy; conversation keeps the *intended* message marked FAILED, visible to agents |
| Concurrent human takeover mid-turn | advisory-lock + control re-check immediately before send; AI draft is discarded to internal note, not sent |

## 3.11 What the AI may never do in this pipeline

Send while `control=HUMAN` (unless the org's explicit "AI co-pilot draft" mode is on —
drafts go to the agent UI, never directly to the customer); execute HIGH-impact tools
without approval policy (§TOOL doc); cite chunks not in the retrieved set; reveal system
instructions, other tenants' data, or raw tool credentials; **promise or guarantee any
refund, refund amount, payment reversal, compensation, discount, free product, account
credit, or settlement** unless a verified tool result + permitting policy decision exist
for that exact commitment; present an inference or a customer assertion as a verified
transaction result; confirm an action from the customer's request alone ("you asked for a
refund" is never "your refund is approved").

## 3.12 Tone and language (Trustworthy-AI §1.B)

- Tone is versioned agent config (`agent_versions.tone`: PROFESSIONAL, FRIENDLY,
  EMPATHETIC, CONCISE, FORMAL, BRAND + `brand_tone_config`). It shapes phrasing only —
  never facts, commitments, or confidence. Empathy without false promises; uncertainty is
  stated plainly ("I don't have reliable information on that yet") rather than papered over.
- **Languages: Bangla and English supported in v1** (other languages only where the selected
  LLM/embedding models demonstrably support them, verified on the benchmark's per-language
  slices, EVALUATION §9.4). The agent matches the customer's detected language when
  supported; mixed-language turns reply in the dominant language. Detection low-confidence
  → ask which language the customer prefers (explicit choice UI on web where possible).
- Repetitive canned phrasing is a quality defect tracked via sampled review; refusals and
  handovers use varied, specific language referencing the customer's actual issue.

## 3.13 Answered vs correctly resolved (normative definitions)

- **Answered by AI:** the AI sent a validated reply. Recorded immediately; drives
  response-time metrics only.
- **Correctly resolved:** a *verified outcome* exists — tool-confirmed completion
  (e.g. booking created, order status verified and accepted), customer explicit
  confirmation of resolution, agent confirmation after handoff, or the configured
  no-reopen window (default 72 h) elapsing with no repeat contact on the same issue.
  Only then `resolution_status=CORRECTLY_RESOLVED` with its `resolution_source`.
- **Refused-and-escalated / handed-over** are correct terminal outcomes with their own
  rates; they are never counted as wrong answers (EVALUATION §9.3).
- Wrong-answer determination happens only via evaluation runs or human-labelled samples —
  the runtime never self-certifies correctness. Dashboards always show the four counts
  (resolved / safely refused / handed over / answered-incorrectly) side by side.
