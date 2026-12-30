from __future__ import annotations

import logging
import os

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import Principal, get_principal
from app.db.models import AuditEvent
from app.db.session import get_db, init_db
from app.routes import (
    agents,
    analytics,
    auth,
    channels,
    conversations,
    evaluation,
    knowledge,
    orgs,
    tickets,
    tools,
)

logging.basicConfig(level=get_settings().log_level,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("support-platform")


class _RateLimitMiddleware:
    """Minimal in-memory rate limiting for abuse-prone endpoints (audit F-08).

    Per-process counters keyed by (client IP, path): /auth/register 20/min,
    /auth/login 30/min, /widget/token 60/min. Production should move this to
    Redis/edge limiting (documented limitation); it raises the bar against
    credential stuffing and token-endpoint scraping in single-instance deploys.
    """

    LIMITS = {"/auth/register": 20, "/auth/login": 30, "/widget/token": 60}

    def __init__(self, app):
        self.app = app
        self.hits: dict[tuple[str, str], list[float]] = {}

    async def __call__(self, scope, receive, send):
        if os.environ.get("RATE_LIMIT_DISABLED") == "1":
            await self.app(scope, receive, send)
            return
        if scope["type"] == "http" and scope["path"] in self.LIMITS:
            import time as _time

            from starlette.responses import JSONResponse

            client = (scope.get("client") or ("unknown", 0))[0]
            key = (client, scope["path"])
            now = _time.monotonic()
            bucket = [t for t in self.hits.get(key, []) if now - t < 60]
            if len(bucket) >= self.LIMITS[scope["path"]]:
                resp = JSONResponse({"detail": "Rate limit exceeded; slow down"}, status_code=429)
                await resp(scope, receive, send)
                return
            bucket.append(now)
            self.hits[key] = bucket
        await self.app(scope, receive, send)


def create_app() -> FastAPI:
    app = FastAPI(title="Enterprise AI Customer Support Platform",
                  description="Trustworthy AI support: policy-gated tools, custom RAG, human handover.",
                  version="0.1.0")
    settings = get_settings()
    app.add_middleware(_RateLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.on_event("startup")
    async def _startup():
        await init_db()
        log.info("database ready (auto_create_tables=%s)", settings.auto_create_tables)

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "support-platform-api", "environment": settings.environment,
                "llm_provider": settings.llm_provider, "embedding_provider": settings.embedding_provider}

    app.include_router(auth.router)
    app.include_router(orgs.router)
    app.include_router(agents.router)
    app.include_router(knowledge.router)
    app.include_router(conversations.router)
    app.include_router(tickets.router)
    app.include_router(tools.router)
    app.include_router(channels.router)
    app.include_router(analytics.router)
    app.include_router(evaluation.router)

    @app.get("/audit")
    async def list_audit(principal: Principal = Depends(get_principal),
                         db: AsyncSession = Depends(get_db)):
        from app.core.deps import require_role
        if not principal.has_role_at_least("ADMIN"):
            from fastapi import HTTPException
            raise HTTPException(403, "Requires ADMIN+")
        rows = (await db.execute(select(AuditEvent).where(
            AuditEvent.organization_id == principal.organization_id)
            .order_by(AuditEvent.created_at.desc()).limit(200))).scalars().all()
        return [{"id": r.id, "actor_type": r.actor_type, "action": r.action,
                 "entity_type": r.entity_type, "entity_id": r.entity_id, "detail": r.detail,
                 "created_at": r.created_at} for r in rows]

    return app


app = create_app()
