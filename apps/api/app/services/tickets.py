from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Ticket, TicketEvent


async def create_ticket(db: AsyncSession, *, org_id: str, customer_id: str,
                        conversation_id: str | None = None, category: str = "general",
                        subject: str = "", description: str = "", priority: str = "P3",
                        workspace_id: str | None = None) -> Ticket:
    now = datetime.now(timezone.utc)
    sla_hours = {"P1": 1, "P2": 4, "P3": 24, "P4": 72}.get(priority, 24)
    ticket = Ticket(
        organization_id=org_id, workspace_id=workspace_id, customer_id=customer_id,
        conversation_id=conversation_id, category=category, priority=priority,
        subject=subject or category, description=description,
        sla_due_at=now + timedelta(hours=sla_hours),
    )
    db.add(ticket)
    await db.flush()
    await add_ticket_event(db, ticket, actor_type="AI", event_type="CREATED",
                           payload={"category": category, "priority": priority})
    return ticket


async def add_ticket_event(db: AsyncSession, ticket: Ticket, *, actor_type: str,
                           actor_id: str | None = None, event_type: str, payload: dict | None = None):
    db.add(TicketEvent(organization_id=ticket.organization_id, ticket_id=ticket.id,
                       actor_type=actor_type, actor_id=actor_id, event_type=event_type,
                       payload=payload or {}))
    await db.flush()


async def get_ticket_for_org(db: AsyncSession, org_id: str, ticket_id: str) -> Ticket | None:
    return (await db.execute(select(Ticket).where(
        Ticket.id == ticket_id, Ticket.organization_id == org_id))).scalar_one_or_none()
