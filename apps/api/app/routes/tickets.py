from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, audit, get_principal, require_role
from app.db.models import RefundCase, Ticket, TicketEvent, TicketNote
from app.db.session import get_db
from app.services.tickets import add_ticket_event, create_ticket, get_ticket_for_org

router = APIRouter(tags=["tickets"])

TICKET_STATUSES = {"OPEN", "IN_PROGRESS", "WAITING_FOR_CUSTOMER", "WAITING_FOR_INTERNAL_TEAM", "RESOLVED", "CLOSED"}
REFUND_TRANSITIONS = {
    "REQUESTED": {"ELIGIBILITY_CHECKING", "REJECTED"},
    "ELIGIBILITY_CHECKING": {"ELIGIBLE", "NOT_ELIGIBLE", "PENDING_APPROVAL"},
    "ELIGIBLE": {"PENDING_APPROVAL"},
    "NOT_ELIGIBLE": set(),
    "PENDING_APPROVAL": {"APPROVED", "REJECTED"},
    "APPROVED": {"PROCESSING"},
    "REJECTED": set(),
    "PROCESSING": {"COMPLETED", "FAILED"},
    "COMPLETED": set(),
    "FAILED": {"PROCESSING"},
}


def _ticket_out(t: Ticket) -> dict:
    return {"id": t.id, "organization_id": t.organization_id, "customer_id": t.customer_id,
            "conversation_id": t.conversation_id, "category": t.category, "priority": t.priority,
            "status": t.status, "assignee_user_id": t.assignee_user_id, "subject": t.subject,
            "description": t.description, "sla_due_at": t.sla_due_at,
            "first_response_at": t.first_response_at, "resolved_at": t.resolved_at,
            "data_origin": t.data_origin, "created_at": t.created_at}


def _refund_out(r: RefundCase) -> dict:
    return {"id": r.id, "ticket_id": r.ticket_id, "customer_id": r.customer_id,
            "state": r.state, "requested_amount_minor": r.requested_amount_minor,
            "verified_amount_minor": r.verified_amount_minor, "currency": r.currency,
            "approved_by_user_id": r.approved_by_user_id, "state_history": r.state_history,
            "created_at": r.created_at, "completed_at": r.completed_at}


class TicketIn(BaseModel):
    customer_id: str
    conversation_id: str | None = None
    category: str = "general"
    priority: str = "P3"
    subject: str = ""
    description: str = ""


@router.post("/tickets", status_code=201)
async def create_ticket_endpoint(body: TicketIn, principal: Principal = Depends(require_role("SUPPORT_AGENT")),
                                 db: AsyncSession = Depends(get_db)):
    ticket = await create_ticket(db, org_id=principal.organization_id, customer_id=body.customer_id,
                                 conversation_id=body.conversation_id, category=body.category,
                                 subject=body.subject, description=body.description, priority=body.priority)
    await db.commit()
    await db.refresh(ticket)
    return _ticket_out(ticket)


@router.get("/tickets")
async def list_tickets(principal: Principal = Depends(get_principal), db: AsyncSession = Depends(get_db),
                       status_filter: str | None = None):
    q = select(Ticket).where(Ticket.organization_id == principal.organization_id)
    if status_filter:
        q = q.where(Ticket.status == status_filter)
    rows = (await db.execute(q.order_by(Ticket.created_at.desc()).limit(200))).scalars().all()
    return [_ticket_out(t) for t in rows]


@router.get("/tickets/{ticket_id}")
async def get_ticket(ticket_id: str, principal: Principal = Depends(get_principal),
                     db: AsyncSession = Depends(get_db)):
    ticket = await get_ticket_for_org(db, principal.organization_id, ticket_id)
    if ticket is None:
        raise HTTPException(404, "Ticket not found")
    events = (await db.execute(select(TicketEvent).where(TicketEvent.ticket_id == ticket.id)
                               .order_by(TicketEvent.created_at))).scalars().all()
    notes = (await db.execute(select(TicketNote).where(TicketNote.ticket_id == ticket.id)
                              .order_by(TicketNote.created_at))).scalars().all()
    out = _ticket_out(ticket)
    out["events"] = [{"id": e.id, "actor_type": e.actor_type, "event_type": e.event_type,
                      "payload": e.payload, "created_at": e.created_at} for e in events]
    out["notes"] = [{"id": n.id, "author_user_id": n.author_user_id, "body": n.body,
                     "visibility": n.visibility, "created_at": n.created_at} for n in notes]
    return out


class TicketPatch(BaseModel):
    status: str | None = None
    assignee_user_id: str | None = None
    priority: str | None = None


@router.patch("/tickets/{ticket_id}")
async def patch_ticket(ticket_id: str, body: TicketPatch,
                       principal: Principal = Depends(require_role("SUPPORT_AGENT")),
                       db: AsyncSession = Depends(get_db)):
    ticket = await get_ticket_for_org(db, principal.organization_id, ticket_id)
    if ticket is None:
        raise HTTPException(404, "Ticket not found")
    if body.status is not None:
        if body.status not in TICKET_STATUSES:
            raise HTTPException(422, f"Invalid status. Allowed: {sorted(TICKET_STATUSES)}")
        ticket.status = body.status
        if body.status == "RESOLVED" and not ticket.resolved_at:
            ticket.resolved_at = datetime.now(timezone.utc)
        if body.status == "CLOSED":
            ticket.closed_at = datetime.now(timezone.utc)
        await add_ticket_event(db, ticket, actor_type="USER", actor_id=principal.user_id,
                               event_type="STATUS_CHANGED", payload={"status": body.status})
    if body.assignee_user_id is not None:
        ticket.assignee_user_id = body.assignee_user_id
        await add_ticket_event(db, ticket, actor_type="USER", actor_id=principal.user_id,
                               event_type="ASSIGNED", payload={"assignee_user_id": body.assignee_user_id})
    if body.priority is not None:
        ticket.priority = body.priority
    await audit(db, organization_id=principal.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="ticket.updated", entity_type="ticket", entity_id=ticket.id)
    await db.commit()
    await db.refresh(ticket)
    return _ticket_out(ticket)


class NoteIn(BaseModel):
    body: str


@router.post("/tickets/{ticket_id}/notes", status_code=201)
async def add_note(ticket_id: str, body: NoteIn,
                   principal: Principal = Depends(require_role("SUPPORT_AGENT")),
                   db: AsyncSession = Depends(get_db)):
    ticket = await get_ticket_for_org(db, principal.organization_id, ticket_id)
    if ticket is None:
        raise HTTPException(404, "Ticket not found")
    note = TicketNote(organization_id=principal.organization_id, ticket_id=ticket.id,
                      author_user_id=principal.user_id, body=body.body, visibility="INTERNAL")
    db.add(note)
    await add_ticket_event(db, ticket, actor_type="USER", actor_id=principal.user_id,
                           event_type="NOTE_ADDED", payload={})
    await db.commit()
    await db.refresh(note)
    return {"id": note.id, "ticket_id": note.ticket_id, "body": note.body, "created_at": note.created_at}


@router.get("/refund-cases")
async def list_refund_cases(principal: Principal = Depends(get_principal), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(RefundCase).where(
        RefundCase.organization_id == principal.organization_id)
        .order_by(RefundCase.created_at.desc()).limit(200))).scalars().all()
    return [_refund_out(r) for r in rows]


class RefundTransitionIn(BaseModel):
    state: str
    verified_amount_minor: int | None = None
    note: str = ""


@router.post("/refund-cases/{case_id}/transition")
async def transition_refund(case_id: str, body: RefundTransitionIn,
                            principal: Principal = Depends(require_role("SUPPORT_MANAGER")),
                            db: AsyncSession = Depends(get_db)):
    """Human-driven state transition. The LLM can never call this.

    APPROVED requires the approver identity recorded here; COMPLETED should only be
    set after the external payment system confirms (recorded via `note` reference).
    """
    case = (await db.execute(select(RefundCase).where(
        RefundCase.id == case_id, RefundCase.organization_id == principal.organization_id))).scalar_one_or_none()
    if case is None:
        raise HTTPException(404, "Refund case not found")
    allowed = REFUND_TRANSITIONS.get(case.state, set())
    if body.state not in allowed:
        raise HTTPException(422, f"Transition {case.state} -> {body.state} is not allowed. Allowed: {sorted(allowed)}")
    case.state = body.state
    if body.state == "APPROVED":
        case.approved_by_user_id = principal.user_id
    if body.verified_amount_minor is not None:
        case.verified_amount_minor = body.verified_amount_minor
    if body.state == "COMPLETED":
        case.completed_at = datetime.now(timezone.utc)
    history = list(case.state_history or [])
    history.append({"state": body.state, "actor_user_id": principal.user_id, "note": body.note,
                    "at": datetime.now(timezone.utc).isoformat()})
    case.state_history = history
    await audit(db, organization_id=principal.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="refund.transition", entity_type="refund_case",
                entity_id=case.id, detail={"to_state": body.state})
    await db.commit()
    await db.refresh(case)
    return _refund_out(case)
