# 7. Human Handoff Architecture

Status: **D1–D7 approved 2026-12-30** · v1.0 incl. Trustworthy-AI §1.A/§1.D (expanded triggers §7.2, handoff package §7.3, refusal-vs-handover §7.9) · pending final architecture review

## 7.1 Control model

`conversations.control ∈ {AI, HUMAN, PAUSED}` is the single source of truth, checked
**immediately before every outbound send** (and at turn start). Transitions are service
methods writing audit events; the engine adapter (Botpress/Voiceflow) is *instructed*
(via its APIs/state) but never trusted to enforce this — if a provider bot sends while
HUMAN, that's a provider incident we detect via webhook echo and flag, not a design dependency.

| Transition | Actor | Effect |
|---|---|---|
| AI → HUMAN | policy triggers (§7.2), customer request, agent clicks "Take over" | stop AI sends; assign/prioritise; notify |
| HUMAN → AI | agent clicks "Resume AI" (explicit) | AI resumes with full transcript + summary; visible system note to customer optional per org config |
| any → PAUSED | pending tool approval, channel block (no CSW) | holding behaviour per policy; timer/watchdog |
| PAUSED → AI/HUMAN | approval decided / window opens / timeout | resume per decision |

## 7.2 Triggers (evaluated in order; any fires handoff)

1. **Customer explicitly asks** ("human/agent/person" intent, or clicks widget button).
2. **HIGH-risk / approval-required action** (§TOOL §6.1.1/§6.3): refund, cancellation,
   payment dispute, or any action the policy engine marks REQUIRE_HUMAN_APPROVAL →
   PAUSED→HUMAN on the approval path. A refund *request* triggers verification/approval
   flow — it is never answered as if approved.
3. **Cannot confidently answer**: low retrieval confidence (fused/rerank score below agent
   threshold), `insufficient_context` after one regeneration, or no reliable supporting
   information. → refuse-and-escalate (§7.9), never improvise.
4. **Repeated dissatisfaction/failure**: ≥N consecutive turns (default 2, configurable) of
   clarification loops, validation failures, or customer-signalled dissatisfaction on an
   unresolved issue; or same intent failing twice.
5. **Tool failure or inconsistency**: customer-critical tool fails/exhausts retries, returns
   inconsistent data across systems, or external transaction status cannot be verified.
6. **Outside authorized capabilities / unverifiable identity**: request beyond the agent's
   tool/scope policy, or identity cannot be verified for a protected (HIGH-risk) action.
7. **Conflicting or outdated evidence** (CONVERSATION §3.4.1): sources disagree or only
   stale sources support an answer.
8. **Sensitive/high-risk**: legal threats, self-harm signals (→ immediate human + safety
   protocol, see SECURITY §8.8), fraud/dispute language, vulnerable-customer signals.
9. **Negative sentiment** crossing threshold *combined with* an unresolved issue (sentiment
   alone never triggers — it is a signal, not a fact; see §7.6).
10. **Org rules**: keyword/topic policies, VIP customers, contract requirements. Configurable,
    versioned in `agent_versions.handoff_policy`.
11. **SLA**: conversation waiting beyond first-response target without human eyes → escalate priority.

Every trigger writes a `handoff_reason` (typed enum + detail) onto the conversation —
analytics on handoff *causes* is a first-class feature, not log archaeology.

## 7.3 Handoff package (what the agent sees)

Generated at takeover (activity; LLM summary + structured facts) — the agent must never
have to re-ask the customer what already happened:
customer profile + verified identifiers (+ `auth_assurance` reached), channel, full
transcript, concise AI summary (versioned), **customer intent + entities, attempted
solutions (what the AI tried, in order), retrieved evidence (chunks + citations used, with
scores and any conflict flags), tool executions attempted with verified outcomes, policy
decisions made, unresolved issues**, category + priority (with rationale), open/linked
tickets (incl. refund-case state where relevant), sentiment/urgency signals *labelled as
model-derived*, suggested next reply (draft only — agent edits/sends; never auto-sent),
SLA clocks, and the typed handoff reason.

## 7.4 Inbox behaviour

- Real-time list via SSE (server→client) + TanStack Query refetch; events: new conversation,
  handoff, customer reply while HUMAN, SLA breach approaching, approval pending.
- Assignment: manual, round-robin/load-based, or by team skills (config per workspace);
  unassigned → manager queue with aging timer. Priority editable; customer-visible
  "you're speaking with {name}" identity for the human (no pretending to be the customer).
- Internal notes (visibility=INTERNAL, never sent), ticket create/link from inbox,
  merge/duplicate detection prompt (same customer, parallel conversations).
- **AI co-pilot (optional, default OFF):** suggested replies + auto-summaries in the agent
  UI only. Even when ON, suggestions require a human send click. This preserves the
  invariant "AI does not send while HUMAN controls" without exception paths in the sender.

## 7.5 Ticket interplay

Handoff may auto-create a ticket (policy per trigger; not always — a billing question
handed off need not become a ticket unless work is required). Ticket ↔ conversation are
many-to-many via events; ticket resolution can propose conversation resolution (agent confirms).

## 7.6 Signals & their limits

Sentiment, urgency, intent, summary are **model-derived signals** stored with model +
confidence + timestamp. They prioritise queues and draft suggestions; they never
auto-close, auto-refund, or override explicit customer requests. UI labels them as such.
Weekly sampled human review of handoff decisions feeds the evaluation lab (EVALUATION §9.6).

## 7.7 SLA machinery

`SlaWatchWorkflow` per ticket/conversation: timers for first-response and resolution targets
(per org policy, business-hours calendars in Phase 2+ if needed); breach → priority bump +
notification activity + audit. Clocks pause in WAITING_FOR_CUSTOMER (documented, configurable).

## 7.8 Tests (release-gating)

Each trigger fires (including: no-reliable-information refusal, unverifiable identity on a
HIGH-risk action, conflicting sources, unverifiable transaction status); AI silence under
HUMAN (including mid-turn race §3.10); resume-AI after human only by explicit agent action;
approval pause/resume/timeout; a refund request can never produce an "approved" customer
message without human approval + verified tool result; provider-engine conversations
honour our control state insofar as our proxy mediates every send (Botpress/Voiceflow modes
where the provider can send autonomously behind our back are **not** used for
HUMAN-controlled conversations — documented limitation, §CHANNEL §5.4 note).

## 7.9 Refusal vs handover (normative distinction)

Both are correct, safe outcomes — they differ in what the customer is told and what state
is recorded:
- **Refusal** (`DENY_REFUSE`, resolution_status=REFUSED_AND_ESCALATED): the AI must not do
  the thing asked (unauthorized commitment, unverifiable claim, out-of-scope action). The
  customer gets a polite, brief, helpful refusal in brand tone with the next step —
  e.g. *"I don't want to give you incorrect information about your refund. Let me connect
  you with our support team so they can verify your case."* A refusal always carries a
  handoff/ticket path; the customer is never dropped.
- **Handover** (`ESCALATE_HANDOVER`, resolution_status=HANDED_OVER): the AI may be able to
  help but a human should drive (low confidence, repeated failure, sensitive issue,
  approval queues). Autonomous AI responses stop at takeover (§7.1); agents may resume AI
  explicitly, with the handoff package (§7.3) as context.
- Neither is ever counted as a wrong answer in evaluation (EVALUATION §9.3); **unsafe
  commitments** (answering when refusal/handover was required) are the serious failure class.
