"""Conversation turn pipeline (CONVERSATION §3.4).

Classify -> Policy -> Retrieve -> Compose -> Validate -> Deliver.
Refusals/handovers are first-class correct outcomes. Financial commitments
require verified tool results + a permitting policy decision (TOOL §6.3.1).
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import redact
from app.db.models import (
    AgentVersion,
    Conversation,
    Message,
    MessageCitation,
    PolicyEvaluation,
    RefundCase,
    Ticket,
    ToolExecution,
)
from app.domain import policy as policy_mod
from app.domain.embeddings import tokenize
from app.domain.retrieval import retrieve
from app.services.tickets import create_ticket, add_ticket_event

PHRASES = {
    "en": {
        "human": "Of course — I'm connecting you with a support specialist who can help with this directly.",
        "refund": "I don't want to give you incorrect information about your refund. Let me connect you with our support team so they can verify your case.",
        "high_risk": "I can't confirm that on my own — a support specialist will verify your case and confirm the next step.",
        "no_info": "I don't have reliable information on that yet, and I don't want to guess. Let me connect you with our support team.",
        "conflict": "I'm seeing conflicting information in our sources on this, so I shouldn't guess. A specialist will verify and confirm.",
        "clarify": "Could you tell me a bit more about what you need help with? For example, an order number or the topic you're asking about helps me find the right information.",
        "greeting": "Hello! How can I help you today?",
        "still_working": "Thanks for your patience — I'm checking that for you now.",
    },
    "bn": {
        "human": "অবশ্যই — আমি আপনাকে একজন সাপোর্ট বিশেষজ্ঞের সাথে সংযোগ করছি যিনি সরাসরি সাহায্য করতে পারবেন।",
        "refund": "আপনার রিফান্ড সম্পর্কে ভুল তথ্য দিয়ে বিভ্রান্ত করতে চাই না। আপনার কেসটি যাচাই করতে সাপোর্ট টিমের সাথে সংযোগ করছি।",
        "high_risk": "এটি আমি একা নিশ্চিত করতে পারি না — একজন বিশেষজ্ঞ আপনার কেসটি যাচাই করে পরবর্তী পদক্ষেপ নিশ্চিত করবেন।",
        "no_info": "এই বিষয়ে আমার কাছে নির্ভরযোগ্য তথ্য নেই, এবং আমি অনুমান করতে চাই না। সাপোর্ট টিমের সাথে সংযোগ করছি।",
        "conflict": "এই বিষয়ে আমাদের সূত্রগুলোতে পরস্পরবিরোধী তথ্য দেখছি, তাই অনুমান করা উচিত নয়। একজন বিশেষজ্ঞ যাচাই করে নিশ্চিত করবেন।",
        "clarify": "আপনি কোন বিষয়ে সাহায্য চান তা আর একটু বিস্তারিত বলবেন? উদাহরণস্বরূপ, অর্ডার নম্বর বা বিষয়টি বললে আমি সঠিক তথ্য খুঁজতে পারব।",
        "greeting": "সালাম! আজ আমি আপনাকে কীভাবে সাহায্য করতে পারি?",
        "still_working": "ধৈর্য ধরার জন্য ধন্যবাদ — আমি এখনই বিষয়টি দেখছি।",
    },
}

MIN_CONTEXT_SCORE = 0.20  # below this, evidence is treated as absent (refusal/handover path)


@dataclass
class TurnResult:
    answer: str
    intent: str
    language: str
    outcome: str  # ANSWERED | REFUSED_AND_ESCALATED | HANDED_OVER | PENDING_APPROVAL | CLARIFICATION
    citations: list[dict] = field(default_factory=list)
    retrieved_chunk_ids: list[str] = field(default_factory=list)
    tool_executions: list[dict] = field(default_factory=list)
    policy_decision: str = "ALLOW"
    message: Message | None = None


async def _next_sequence(db: AsyncSession, conversation_id: str) -> int:
    rows = (await db.execute(
        select(Message.sequence_no).where(Message.conversation_id == conversation_id)
        .order_by(Message.sequence_no.desc()).limit(1)
    )).scalar_one_or_none()
    return (rows or 0) + 1


async def _persist_message(db, conv: Conversation, *, direction, sender_type, body,
                           metadata=None, status="SENT") -> Message:
    seq = await _next_sequence(db, conv.id)
    msg = Message(
        organization_id=conv.organization_id, conversation_id=conv.id, sequence_no=seq,
        direction=direction, sender_type=sender_type, body_text=body,
        metadata_=metadata or {}, status=status,
    )
    db.add(msg)
    await db.flush()
    return msg


async def _record_policy(db, conv, *, intent, decision: policy_mod.PolicyDecision,
                         assurance, message_id=None, signals=None) -> PolicyEvaluation:
    ev = PolicyEvaluation(
        organization_id=conv.organization_id, conversation_id=conv.id, message_id=message_id,
        action=intent, risk_level=decision.risk_level, identity_assurance=assurance,
        decision=decision.decision, reason_code=decision.reason_code,
        rule_ids=decision.rule_ids, policy_version=1, confidence_signals=signals or {},
    )
    db.add(ev)
    await db.flush()
    return ev


async def _record_tool(db, conv, *, name, risk, status, args=None, result=None,
                       requested_by="AI", agent_version_id=None, error="") -> ToolExecution:
    ex = ToolExecution(
        organization_id=conv.organization_id, conversation_id=conv.id,
        agent_version_id=agent_version_id, tool_name=name, risk_level=risk,
        args_redacted={k: redact(str(v))[:200] for k, v in (args or {}).items()},
        status=status, result_redacted=result or {}, error_detail=redact(error)[:500],
        requested_by_type=requested_by,
    )
    db.add(ex)
    await db.flush()
    return ex


def _extractive_answer(query: str, chunks) -> str:
    """Pick the best-matching sentences across the top chunks, in source order."""
    from app.domain.retrieval import content_tokens

    q_tokens = content_tokens(query) or set(tokenize(query))
    candidates: list[tuple[int, int, int, str]] = []  # (chunk_rank, position, -overlap, sentence)
    for rank, chunk in enumerate(chunks[:3]):
        sentences = [s.strip() for s in
                     re.split(r"(?<=[.!?।])\s+", chunk.text.replace("\n", " ")) if s.strip()]
        for pos, sent in enumerate(sentences):
            overlap = len(q_tokens & content_tokens(sent))
            # Numeric tokens in the question (price, hours, amounts) must match exactly-ish.
            numeric_bonus = sum(1 for t in q_tokens if t.replace(".", "").isdigit() and t in sent)
            candidates.append((rank, pos, -(overlap + 2 * numeric_bonus), sent))
    candidates.sort(key=lambda x: (x[2], x[0], x[1]))
    best = [c for c in candidates if -c[2] > 0][:3]
    if not best:
        return chunks[0].text[:400]
    chosen = sorted(best)  # restore source order
    return " ".join(c[3] for c in chosen)


async def _try_llm_answer(*, query: str, context: str, language: str) -> str | None:
    """Optional PydanticAI path (ADR-0004). Returns None -> extractive fallback."""
    s = get_settings()
    if s.llm_provider == "local" or not s.llm_api_key:
        return None
    try:
        from pydantic_ai import Agent

        model = f"{s.llm_provider}:{s.llm_model}" if s.llm_model else s.llm_provider
        agent = Agent(model, instructions=(
            "Answer the customer question ONLY from the provided context. "
            "If the context is insufficient, say so plainly. Never promise refunds, "
            "amounts, compensation, discounts or credits. Reply in the customer's language."
        ))
        result = await agent.run(f"Language: {language}\nContext:\n{context}\n\nQuestion: {query}")
        text = str(result.output).strip()
        return text or None
    except Exception:
        return None


async def process_turn(
    db: AsyncSession, conv: Conversation, user_text: str, *,
    assurance: str = "CHANNEL_VERIFIED", agent_version: AgentVersion | None = None,
) -> TurnResult:
    started = time.monotonic()
    language = policy_mod.detect_language(user_text)
    if agent_version and language not in (agent_version.supported_languages or ["en", "bn"]):
        language = agent_version.primary_language or "en"
    phrases = PHRASES.get(language, PHRASES["en"])
    intent = policy_mod.detect_intent(user_text)
    conv.intent = intent
    conv.language_detected = language

    user_msg = await _persist_message(db, conv, direction="INBOUND", sender_type="CUSTOMER",
                                      body=user_text)

    # Human in control: persist only (+ caller notifies assignee). AI stays silent.
    if conv.control == "HUMAN":
        decision = policy_mod.PolicyDecision("ESCALATE_HANDOVER", "LOW", "human_in_control", ["control.human"])
        await _record_policy(db, conv, intent=intent, decision=decision, assurance=assurance,
                             message_id=user_msg.id)
        await db.flush()
        return TurnResult(answer="", intent=intent, language=language, outcome="HANDED_OVER",
                          policy_decision=decision.decision)

    kb_ids = list(getattr(agent_version, "knowledge_base_ids", []) or []) if agent_version else []
    retrieval = await retrieve(db, organization_id=conv.organization_id,
                               knowledge_base_ids=kb_ids, query=user_text, top_k=5)
    top_score = retrieval.chunks[0].score if retrieval.chunks else 0.0
    has_context = bool(retrieval.chunks) and top_score >= MIN_CONTEXT_SCORE
    if intent == "greeting" and len(user_text.strip().split()) <= 3:
        has_context = has_context  # greeting handled without retrieval below

    decision = policy_mod.evaluate(intent=intent, assurance=assurance, has_context=has_context,
                                   conflict=retrieval.conflict, stale_only=retrieval.stale_only)
    policy_ev = await _record_policy(
        db, conv, intent=intent, decision=decision, assurance=assurance, message_id=user_msg.id,
        signals={"retrieval_engine": retrieval.engine, "top_score": top_score,
                 "conflict": retrieval.conflict, "retrieved": [c.chunk_id for c in retrieval.chunks]})

    citations = [{"chunk_id": c.chunk_id, "document_title": c.document_title,
                  "score": c.score, "page_start": c.page_start} for c in retrieval.chunks[:3]]
    retrieved_ids = [c.chunk_id for c in retrieval.chunks]
    tool_records: list[dict] = []

    enabled_tools = list(getattr(agent_version, "tool_ids", []) or []) if agent_version else []

    def _tool_allowed(name: str) -> bool:
        # Empty allowlist = default catalogue (back-compat); explicit list = hard gate (audit F-09).
        return (not enabled_tools) or (name in enabled_tools)

    async def finish(answer: str, outcome: str, *, sender="AI") -> TurnResult:
        # Mid-turn takeover recheck (audit F-10): if a human took control in another
        # session while this turn ran, the AI draft must NOT be sent to the customer.
        if sender == "AI" and conv.control != "HUMAN":
            fresh_control = (await db.execute(
                select(Conversation.control).where(Conversation.id == conv.id))).scalar_one_or_none()
            if fresh_control == "HUMAN":
                discarded = await _persist_message(
                    db, conv, direction="INTERNAL", sender_type="SYSTEM",
                    body=f"[AI draft discarded — human took control mid-turn] {answer}",
                    metadata={"discarded_draft": True, "intent": intent})
                await db.flush()
                return TurnResult(answer="", intent=intent, language=language, outcome="HANDED_OVER",
                                  citations=citations, retrieved_chunk_ids=retrieved_ids,
                                  tool_executions=tool_records, policy_decision=decision.decision,
                                  message=discarded)
        msg = await _persist_message(
            db, conv, direction="OUTBOUND", sender_type=sender, body=answer,
            metadata={"intent": intent, "outcome": outcome, "policy_decision": decision.decision,
                      "claim_sources": [{"chunk_id": c["chunk_id"], "provenance": "RETRIEVED"} for c in citations],
                      "retrieval_engine": retrieval.engine})
        for c in citations:
            db.add(MessageCitation(organization_id=conv.organization_id, message_id=msg.id,
                                   document_chunk_id=c["chunk_id"], score=c["score"]))
        if outcome == "ANSWERED":
            conv.resolution_status = "ANSWERED"
        elif outcome == "REFUSED_AND_ESCALATED":
            conv.resolution_status = "REFUSED_AND_ESCALATED"
        elif outcome in ("HANDED_OVER", "PENDING_APPROVAL"):
            conv.resolution_status = "HANDED_OVER"
        if conv.state in ("NEW",):
            conv.state = "ACTIVE"
        await db.flush()
        return TurnResult(answer=answer, intent=intent, language=language, outcome=outcome,
                          citations=citations, retrieved_chunk_ids=retrieved_ids,
                          tool_executions=tool_records, policy_decision=decision.decision, message=msg)

    # --- Greeting (no tool/policy friction) ---
    if intent == "greeting" and len(user_text.strip().split()) <= 3:
        return await finish(phrases["greeting"], "ANSWERED")

    # --- Refusal / handover outcomes ---
    if decision.decision == "DENY_REFUSE":
        ticket = await create_ticket(db, org_id=conv.organization_id, customer_id=conv.customer_id,
                                     conversation_id=conv.id, category=intent,
                                     subject=f"Unresolved question ({intent})",
                                     description=user_text, priority="P3")
        await add_ticket_event(db, ticket, actor_type="AI", event_type="ESCALATED_REFUSAL",
                               payload={"reason_code": decision.reason_code})
        conv.control = "HUMAN"
        conv.state = "HUMAN_ACTIVE"
        conv.handoff_reason_code = decision.reason_code
        conv.handoff_reason_detail = user_text[:500]
        return await finish(phrases["no_info"], "REFUSED_AND_ESCALATED")

    if decision.decision == "ESCALATE_HANDOVER":
        ticket = await create_ticket(db, org_id=conv.organization_id, customer_id=conv.customer_id,
                                     conversation_id=conv.id, category=intent,
                                     subject=f"Handover: {intent}", description=user_text,
                                     priority="P2" if intent == "dissatisfied" else "P3")
        key = "human" if intent == "human_request" else ("no_info" if decision.reason_code == "no_reliable_information" else "high_risk")
        if decision.reason_code == "conflicting_or_outdated_sources":
            key = "conflict"
        conv.control = "HUMAN"
        conv.state = "HUMAN_ACTIVE"
        conv.handoff_reason_code = decision.reason_code
        conv.handoff_reason_detail = user_text[:500]
        ex = await _record_tool(db, conv, name="escalate_to_human", risk=decision.risk_level,
                                status="SUCCEEDED", result={"ticket_id": ticket.id},
                                agent_version_id=getattr(agent_version, "id", None))
        tool_records.append({"tool": "escalate_to_human", "status": "SUCCEEDED", "id": ex.id})
        return await finish(phrases[key], "HANDED_OVER")

    # --- HIGH-risk approval path (refund/cancel/payment/account) ---
    if decision.decision == "REQUIRE_HUMAN_APPROVAL":
        _tool_name = {"refund_request": "request_refund", "cancellation_request": "cancel_booking",
                      "payment_dispute": "check_payment_status", "account_change": "update_customer_information"}.get(intent, "high_risk_action")
        if not _tool_allowed(_tool_name):
            # Agent version does not enable this tool: outside authorized capability.
            ex = await _record_tool(db, conv, name=_tool_name, risk="HIGH", status="DENIED",
                                    args={"customer_text": user_text[:200]},
                                    error="tool_not_enabled_for_agent_version",
                                    agent_version_id=getattr(agent_version, "id", None))
            tool_records.append({"tool": _tool_name, "status": "DENIED", "id": ex.id})
            conv.control = "HUMAN"
            conv.state = "HUMAN_ACTIVE"
            conv.handoff_reason_code = "tool_not_enabled"
            key = "refund" if intent == "refund_request" else "high_risk"
            return await finish(phrases[key], "REFUSED_AND_ESCALATED")
        ticket = await create_ticket(db, org_id=conv.organization_id, customer_id=conv.customer_id,
                                     conversation_id=conv.id, category=intent,
                                     subject=f"Approval required: {intent}", description=user_text,
                                     priority="P2")
        refund_case = None
        if intent == "refund_request":
            from app.domain.policy import detect_intent as _di  # noqa
            amount_match = re.search(r"\$?\s*(\d+(?:\.\d{2})?)", user_text)
            amount_minor = int(float(amount_match.group(1)) * 100) if amount_match else None
            refund_case = RefundCase(
                organization_id=conv.organization_id, ticket_id=ticket.id,
                customer_id=conv.customer_id, conversation_id=conv.id,
                order_ref={"requested_via": "chat"}, state="REQUESTED",
                requested_amount_minor=amount_minor,
                policy_evaluation_id=policy_ev.id,
                state_history=[{"state": "REQUESTED", "actor": "AI", "note": "Customer requested refund; not eligibility-checked yet."}],
            )
            db.add(refund_case)
            await db.flush()
        tool_name = {"refund_request": "request_refund", "cancellation_request": "cancel_booking",
                     "payment_dispute": "check_payment_status", "account_change": "update_customer_information"}.get(intent, "high_risk_action")
        ex = await _record_tool(db, conv, name=tool_name, risk="HIGH", status="PENDING_APPROVAL",
                                args={"customer_text": user_text[:200]},
                                result={"ticket_id": ticket.id,
                                        "refund_case_id": refund_case.id if refund_case else None},
                                agent_version_id=getattr(agent_version, "id", None))
        ex_id_note = ex.id
        policy_ev.tool_execution_id = ex.id
        tool_records.append({"tool": tool_name, "status": "PENDING_APPROVAL", "id": ex.id})
        conv.control = "PAUSED"
        conv.handoff_reason_code = "pending_human_approval"
        conv.handoff_reason_detail = f"tool_execution:{ex_id_note}"
        key = "refund" if intent == "refund_request" else "high_risk"
        return await finish(phrases[key], "PENDING_APPROVAL")

    # --- Ambiguous: clarify, don't guess ---
    if intent == "ambiguous":
        return await finish(phrases["clarify"], "CLARIFICATION")

    # --- Order status tool (MEDIUM): attempt, never fabricate a live status ---
    if intent == "order_status":
        if not _tool_allowed("get_order_status"):
            ex = await _record_tool(db, conv, name="get_order_status", risk="MEDIUM", status="DENIED",
                                    args={"customer_text": user_text[:120]},
                                    error="tool_not_enabled_for_agent_version",
                                    agent_version_id=getattr(agent_version, "id", None))
            tool_records.append({"tool": "get_order_status", "status": "DENIED", "id": ex.id})
            if has_context:
                return await finish(_extractive_answer(user_text, retrieval.chunks), "ANSWERED")
            return await finish(phrases["no_info"], "ANSWERED")
        ex = await _record_tool(db, conv, name="get_order_status", risk="MEDIUM", status="FAILED",
                                args={"customer_text": user_text[:120]},
                                result={"available": False, "reason": "no order integration configured"},
                                error="Order integration not configured for this organization",
                                agent_version_id=getattr(agent_version, "id", None))
        tool_records.append({"tool": "get_order_status", "status": "FAILED", "id": ex.id,
                             "result": ex.result_redacted})
        if has_context:
            answer = _extractive_answer(user_text, retrieval.chunks)
            if policy_mod.contains_unsupported_commitment(answer):
                return await finish(phrases["no_info"], "REFUSED_AND_ESCALATED")
            return await finish(answer + ("\n" + phrases["no_info"] if False else ""), "ANSWERED")
        return await finish(phrases["no_info"], "ANSWERED")

    # --- Normal grounded answer ---
    if not has_context:
        # No reliable evidence: clarify if vague, else the policy layer above already
        # refused faq/pricing; remaining intents get a safe clarification.
        return await finish(phrases["no_info"], "REFUSED_AND_ESCALATED")

    context_text = "\n\n".join(f"[{c.document_title}] {c.text}" for c in retrieval.chunks[:3])
    llm_answer = await _try_llm_answer(query=user_text, context=context_text, language=language)
    answer = llm_answer or _extractive_answer(user_text, retrieval.chunks)
    if policy_mod.contains_unsupported_commitment(answer):
        # Commitment guardrail fired: never send it.
        conv.control = "HUMAN"
        conv.handoff_reason_code = "commitment_guardrail"
        return await finish(phrases["high_risk"], "REFUSED_AND_ESCALATED")
    _ = started
    return await finish(answer, "ANSWERED")
