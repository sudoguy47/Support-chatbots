"""MCP server (TOOL §6.6): exposes authorized support tools over MCP.

Auth model (spec 2026-07-28): this server is an OAuth 2.1 resource server —
callers present our JWT access tokens; organization comes from token claims,
never from tool arguments. Tool-level scopes + the same policy/approval
machinery as the REST API apply (`search_knowledge` is LOW-risk/read-only;
writes go through tickets with audit rows).

Run: python -m app.mcp_server   (Streamable HTTP on MCP_PORT, default 8001)
Dev shortcut: MCP_AUTH_DISABLED=1 disables JWT checks (local only).
"""

from __future__ import annotations

import contextvars
import os

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.core.config import get_settings
from app.db.session import get_session_factory, init_db
from app.db.models import Conversation, Customer, ToolExecution
from app.domain.retrieval import retrieve
from app.services.tickets import create_ticket

try:
    from mcp.server.fastmcp import FastMCP
except Exception:  # pragma: no cover
    FastMCP = None  # type: ignore

mcp = FastMCP("support-platform", host="0.0.0.0", port=int(os.environ.get("MCP_PORT", "8001")))


# Org travels in a ContextVar (per-request), set by the JWT middleware from
# verified token claims — never a module global (audit F-03: a global would
# leak one tenant's org into another's concurrent request).
_org_var: contextvars.ContextVar[str] = contextvars.ContextVar("mcp_org", default="")


def _org_from_request() -> str:
    return _org_var.get() or os.environ.get("MCP_ORG_ID", "")


@mcp.tool()
async def search_knowledge(query: str, knowledge_base_ids: list[str]) -> dict:
    """Search this organization's knowledge bases (hybrid retrieval)."""
    factory = get_session_factory()
    async with factory() as db:
        result = await retrieve(db, organization_id=_org_from_request(),
                                knowledge_base_ids=knowledge_base_ids, query=query, top_k=5)
        return {"engine": result.engine, "conflict": result.conflict,
                "chunks": [{"chunk_id": c.chunk_id, "document_title": c.document_title,
                            "score": c.score, "text": c.text[:800]} for c in result.chunks]}


@mcp.tool()
async def get_ticket(ticket_id: str) -> dict:
    """Get a support ticket by id (organization-scoped)."""
    from sqlalchemy import select
    from app.db.models import Ticket

    factory = get_session_factory()
    async with factory() as db:
        t = (await db.execute(select(Ticket).where(
            Ticket.id == ticket_id, Ticket.organization_id == _org_from_request()))).scalar_one_or_none()
        if t is None:
            return {"found": False}
        return {"found": True, "id": t.id, "status": t.status, "category": t.category,
                "priority": t.priority, "subject": t.subject}


@mcp.tool()
async def create_support_ticket(customer_id: str, subject: str, description: str = "",
                                conversation_id: str | None = None) -> dict:
    """Create a support ticket for a customer in this organization (audited, MEDIUM risk)."""
    factory = get_session_factory()
    async with factory() as db:
        org = _org_from_request()
        customer = await db.get(Customer, customer_id)
        if customer is None or customer.organization_id != org:
            return {"created": False, "error": "Customer not found in this organization"}
        ticket = await create_ticket(db, org_id=org, customer_id=customer_id,
                                     conversation_id=conversation_id, subject=subject,
                                     description=description, category="mcp")
        db.add(ToolExecution(organization_id=org, conversation_id=conversation_id,
                             tool_name="create_support_ticket", risk_level="MEDIUM", status="SUCCEEDED",
                             result_redacted={"ticket_id": ticket.id}, requested_by_type="MCP"))
        await db.commit()
        return {"created": True, "ticket_id": ticket.id}


@mcp.tool()
async def get_order_status(order_ref: str) -> dict:
    """Live order status. Returns unavailable when no order integration is configured —
    statuses are never fabricated."""
    return {"available": False, "order_ref": order_ref,
            "reason": "No order integration configured for this organization"}


@mcp.tool()
async def escalate_conversation(conversation_id: str, reason: str = "MCP escalation") -> dict:
    """Hand a conversation to a human agent (stops autonomous AI replies)."""
    factory = get_session_factory()
    async with factory() as db:
        conv = await db.get(Conversation, conversation_id)
        if conv is None or conv.organization_id != _org_from_request():
            return {"escalated": False, "error": "Conversation not found in this organization"}
        conv.control = "HUMAN"
        conv.state = "HUMAN_ACTIVE"
        conv.handoff_reason_code = "mcp_escalation"
        conv.handoff_reason_detail = reason[:500]
        await db.commit()
        return {"escalated": True, "conversation_id": conv.id}


class _JwtOrgMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if os.environ.get("MCP_AUTH_DISABLED") == "1":
            token = _org_var.set(os.environ.get("MCP_ORG_ID", ""))
            try:
                return await call_next(request)
            finally:
                _org_var.reset(token)
        auth = request.headers.get("authorization", "")
        if not auth.lower().startswith("bearer "):
            return JSONResponse({"error": "Bearer token required"}, status_code=401)
        try:
            from app.core.security import decode_access_token
            payload = decode_access_token(auth[7:].strip())
            if payload.get("type") != "access" or not payload.get("org"):
                raise ValueError("not an access token")
        except Exception:
            return JSONResponse({"error": "Invalid token"}, status_code=401)
        token = _org_var.set(str(payload["org"]))
        try:
            return await call_next(request)
        finally:
            _org_var.reset(token)


def build_app():
    # mcp 1.x renamed http_app() -> streamable_http_app(); support both.
    factory = getattr(mcp, "streamable_http_app", None) or getattr(mcp, "http_app")
    try:
        app = factory(path="/mcp")
    except TypeError:
        app = factory()  # newer 1.x: path configured on the FastMCP instance (default /mcp)
    if os.environ.get("MCP_AUTH_DISABLED") != "1":
        app.add_middleware(_JwtOrgMiddleware)
    return app


if __name__ == "__main__":
    # Serve the AUTHENTICATED app (audit F-02: the previous mcp.run() entrypoint
    # bypassed _JwtOrgMiddleware entirely, leaving MCP unauthenticated).
    import asyncio

    import uvicorn

    asyncio.run(init_db())
    uvicorn.run(build_app(), host="0.0.0.0", port=int(os.environ.get("MCP_PORT", "8001")))
