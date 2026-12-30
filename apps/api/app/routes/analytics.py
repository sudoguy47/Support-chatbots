from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, get_principal
from app.db.models import (
    Conversation,
    PolicyEvaluation,
    RefundCase,
    Ticket,
    ToolExecution,
    UsageEvent,
)
from app.db.session import get_db

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary")
async def summary(principal: Principal = Depends(get_principal), db: AsyncSession = Depends(get_db)):
    org = principal.organization_id
    conv_rows = (await db.execute(select(Conversation.resolution_status, Conversation.data_origin,
                                         func.count()).where(Conversation.organization_id == org)
                                 .group_by(Conversation.resolution_status, Conversation.data_origin))).all()
    by_resolution = Counter()
    by_origin = Counter()
    for status, origin, n in conv_rows:
        by_resolution[status] += n
        by_origin[origin] += n
    total_convs = sum(by_resolution.values())
    answered = by_resolution.get("ANSWERED", 0)
    resolved = by_resolution.get("CORRECTLY_RESOLVED", 0)
    handed = by_resolution.get("HANDED_OVER", 0)
    refused = by_resolution.get("REFUSED_AND_ESCALATED", 0)

    handoff_reasons = (await db.execute(select(Conversation.handoff_reason_code, func.count()).where(
        Conversation.organization_id == org, Conversation.handoff_reason_code.isnot(None))
        .group_by(Conversation.handoff_reason_code))).all()

    ticket_rows = (await db.execute(select(Ticket.status, func.count()).where(
        Ticket.organization_id == org).group_by(Ticket.status))).all()
    tickets_by_status = {s: n for s, n in ticket_rows}

    tool_rows = (await db.execute(select(ToolExecution.status, func.count()).where(
        ToolExecution.organization_id == org).group_by(ToolExecution.status))).all()
    tools_by_status = {s: n for s, n in tool_rows}
    tool_total = sum(tools_by_status.values())
    tool_success = tools_by_status.get("SUCCEEDED", 0)

    refund_rows = (await db.execute(select(RefundCase.state, func.count()).where(
        RefundCase.organization_id == org).group_by(RefundCase.state))).all()

    refusal_evals = (await db.execute(select(func.count()).where(
        PolicyEvaluation.organization_id == org,
        PolicyEvaluation.decision == "DENY_REFUSE"))).scalar() or 0
    retrieval_failures = (await db.execute(select(func.count()).where(
        PolicyEvaluation.organization_id == org,
        PolicyEvaluation.reason_code == "no_reliable_information"))).scalar() or 0

    usage_rows = (await db.execute(select(
        func.coalesce(func.sum(UsageEvent.input_tokens), 0),
        func.coalesce(func.sum(UsageEvent.output_tokens), 0),
        func.coalesce(func.sum(UsageEvent.cost_microusd_estimate), 0),
        func.count()).where(UsageEvent.organization_id == org))).one()

    return {
        "data_origin": dict(by_origin),
        "data_note": "REAL/SYNTHETIC/IMPORTED are counted separately and never blended; synthetic rows are labelled.",
        "conversations": {
            "total": total_convs,
            "by_resolution_status": dict(by_resolution),
            "answered_by_ai": answered,
            "correctly_resolved": resolved,
            "ai_resolution_rate": round(100 * resolved / total_convs, 2) if total_convs else None,
            "human_handover_rate": round(100 * handed / total_convs, 2) if total_convs else None,
            "refused_and_escalated": refused,
            "handoff_reasons": {r: n for r, n in handoff_reasons},
        },
        "tickets": {"by_status": tickets_by_status,
                    "open": sum(n for s, n in tickets_by_status.items() if s not in ("RESOLVED", "CLOSED"))},
        "tools": {"by_status": tools_by_status,
                  "success_rate": round(100 * tool_success / tool_total, 2) if tool_total else None},
        "refund_cases_by_state": {s: n for s, n in refund_rows},
        "knowledge": {"retrieval_failures": int(retrieval_failures), "refusals": int(refusal_evals)},
        "usage": {
            "input_tokens": int(usage_rows[0] or 0), "output_tokens": int(usage_rows[1] or 0),
            "cost_microusd_estimate_total": int(usage_rows[2] or 0),
            "events": int(usage_rows[3] or 0),
            "cost_per_conversation_microusd": (round(int(usage_rows[2] or 0) / total_convs, 2)
                                               if total_convs else None),
            "cost_note": "Estimates are labelled by cost_source per event; UNKNOWN is never presented as exact.",
        },
        "definitions": {
            "answered_by_ai": "AI sent a validated reply (resolution_status=ANSWERED).",
            "correctly_resolved": "Verified outcome recorded (tool-verified, customer/agent confirmed, or no-reopen window).",
            "wrong_answer_rate": "Computed only from evaluation runs / human-labelled samples — never inferred by the runtime.",
        },
    }
