from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, audit, get_principal, require_role
from app.db.models import Conversation, RefundCase, ToolExecution
from app.db.session import get_db

router = APIRouter(prefix="/tools", tags=["tools"])


TOOL_CATALOGUE = [
    {"name": "search_knowledge", "risk": "LOW", "description": "Hybrid RAG search over agent knowledge bases"},
    {"name": "get_customer_profile", "risk": "MEDIUM", "description": "Read the bound customer's profile"},
    {"name": "get_customer_orders", "risk": "MEDIUM", "description": "List the bound customer's orders (requires order integration)"},
    {"name": "get_order_status", "risk": "MEDIUM", "description": "Live order status (requires order integration; never fabricated)"},
    {"name": "check_payment_status", "risk": "HIGH", "description": "Live payment status by verified reference"},
    {"name": "create_support_ticket", "risk": "MEDIUM", "description": "Create a support ticket for the bound customer"},
    {"name": "get_ticket_status", "risk": "MEDIUM", "description": "Status of the bound customer's ticket"},
    {"name": "add_internal_note", "risk": "MEDIUM", "description": "Add an internal note (agent-visible only)"},
    {"name": "assign_support_ticket", "risk": "MEDIUM", "description": "Assign a ticket to an agent/team"},
    {"name": "escalate_to_human", "risk": "LOW", "description": "Hand conversation to a human with full package"},
    {"name": "create_booking", "risk": "MEDIUM", "description": "Create a booking (requires booking integration)"},
    {"name": "schedule_follow_up", "risk": "MEDIUM", "description": "Schedule a follow-up message/task"},
    {"name": "send_email", "risk": "MEDIUM", "description": "Send email via configured provider"},
    {"name": "send_whatsapp_message", "risk": "MEDIUM", "description": "Send WhatsApp message (CSW/template policy applies)"},
    {"name": "notify_support_team", "risk": "LOW", "description": "Notify the support team"},
    {"name": "generate_support_summary", "risk": "LOW", "description": "Generate a conversation summary"},
    {"name": "trigger_workflow", "risk": "MEDIUM", "description": "Trigger a configured automation workflow"},
    {"name": "request_refund", "risk": "HIGH", "description": "Request refund review — never implies approval; human approval required"},
    {"name": "cancel_booking", "risk": "HIGH", "description": "Cancel a booking — human approval required by default"},
    {"name": "update_customer_information", "risk": "HIGH", "description": "Modify customer account data — step-up verification required"},
]


@router.get("/catalogue")
async def catalogue(principal: Principal = Depends(get_principal)):
    return TOOL_CATALOGUE


def _exec_out(e: ToolExecution) -> dict:
    return {"id": e.id, "tool_name": e.tool_name, "risk_level": e.risk_level, "status": e.status,
            "conversation_id": e.conversation_id, "result": e.result_redacted,
            "error_detail": e.error_detail, "requested_by_type": e.requested_by_type,
            "approved_by_user_id": e.approved_by_user_id, "created_at": e.created_at}


@router.get("/executions")
async def list_executions(principal: Principal = Depends(get_principal), db: AsyncSession = Depends(get_db),
                          pending_only: bool = False):
    q = select(ToolExecution).where(ToolExecution.organization_id == principal.organization_id)
    if pending_only:
        q = q.where(ToolExecution.status == "PENDING_APPROVAL")
    rows = (await db.execute(q.order_by(ToolExecution.created_at.desc()).limit(200))).scalars().all()
    return [_exec_out(e) for e in rows]


class ApprovalIn(BaseModel):
    decision: str  # APPROVE | REJECT
    note: str = ""


@router.post("/executions/{execution_id}/decision")
async def decide_approval(execution_id: str, body: ApprovalIn,
                          principal: Principal = Depends(require_role("SUPPORT_MANAGER")),
                          db: AsyncSession = Depends(get_db)):
    """Human approval gate for HIGH-risk tools (TOOL §6.3).

    APPROVE only records the human decision and advances the underlying case to the
    next *human/verified* state — it never fabricates an external completion.
    """
    if body.decision not in ("APPROVE", "REJECT"):
        raise HTTPException(422, "decision must be APPROVE or REJECT")
    ex = (await db.execute(select(ToolExecution).where(
        ToolExecution.id == execution_id,
        ToolExecution.organization_id == principal.organization_id))).scalar_one_or_none()
    if ex is None:
        raise HTTPException(404, "Tool execution not found")
    if ex.status != "PENDING_APPROVAL":
        raise HTTPException(422, f"Execution is {ex.status}, not PENDING_APPROVAL")
    ex.approved_by_user_id = principal.user_id
    refund_case_id = (ex.result_redacted or {}).get("refund_case_id")
    if body.decision == "APPROVE":
        ex.status = "SUCCEEDED"
        ex.result_redacted = {**(ex.result_redacted or {}), "human_decision": "APPROVED", "note": body.note}
        if refund_case_id:
            case = await db.get(RefundCase, refund_case_id)
            if case and case.organization_id == principal.organization_id and case.state == "REQUESTED":
                case.state = "ELIGIBILITY_CHECKING"
                case.approved_by_user_id = principal.user_id
                case.state_history = list(case.state_history or []) + [
                    {"state": "ELIGIBILITY_CHECKING", "actor_user_id": principal.user_id,
                     "note": "Human approved proceeding to eligibility check (not a refund approval)."}]
    else:
        ex.status = "DENIED"
        ex.result_redacted = {**(ex.result_redacted or {}), "human_decision": "REJECTED", "note": body.note}
        if refund_case_id:
            case = await db.get(RefundCase, refund_case_id)
            if case and case.organization_id == principal.organization_id and case.state == "REQUESTED":
                case.state = "REJECTED"
                case.state_history = list(case.state_history or []) + [
                    {"state": "REJECTED", "actor_user_id": principal.user_id, "note": body.note}]
    if ex.conversation_id:
        conv = await db.get(Conversation, ex.conversation_id)
        if conv and conv.control == "PAUSED":
            conv.control = "HUMAN"
            conv.state = "HUMAN_ACTIVE"
            conv.assigned_user_id = principal.user_id
    await audit(db, organization_id=principal.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="tool.approval_decision", entity_type="tool_execution",
                entity_id=ex.id, detail={"decision": body.decision, "tool": ex.tool_name})
    await db.commit()
    await db.refresh(ex)
    return _exec_out(ex)
