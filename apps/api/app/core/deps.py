from __future__ import annotations

from dataclasses import dataclass, field

import jwt
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.db.models import Membership, User
from app.db.session import get_db

ROLE_RANK = {"VIEWER": 1, "SUPPORT_AGENT": 2, "SUPPORT_MANAGER": 3, "ADMIN": 4, "OWNER": 5}


@dataclass
class Principal:
    user_id: str
    organization_id: str
    roles: list[str] = field(default_factory=list)
    assurance: str = "password"
    source: str = "user"  # user | widget | mcp | service

    @property
    def primary_role(self) -> str:
        return max(self.roles, key=lambda r: ROLE_RANK.get(r, 0), default="VIEWER")

    def has_role_at_least(self, role: str) -> bool:
        return ROLE_RANK.get(self.primary_role, 0) >= ROLE_RANK.get(role, 99)


async def get_principal(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> Principal:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    token = authorization[7:].strip()
    try:
        payload = decode_access_token(token)
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    if payload.get("type") != "access":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not an access token")
    user_id = payload.get("sub", "")
    org_id = payload.get("org", "")
    # Verify user + membership still exist (revocation-friendly).
    user = await db.get(User, user_id)
    if user is None or user.status != "ACTIVE":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User inactive or missing")
    membership = (
        await db.execute(
            select(Membership).where(
                Membership.user_id == user_id, Membership.organization_id == org_id
            )
        )
    ).scalar_one_or_none()
    if membership is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not a member of this organization")
    return Principal(
        user_id=user_id,
        organization_id=org_id,
        roles=[membership.role],
        assurance=str(payload.get("assurance", "password")),
    )


def require_role(min_role: str):
    async def _check(principal: Principal = Depends(get_principal)) -> Principal:
        if not principal.has_role_at_least(min_role):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires role {min_role}+")
        return principal

    return _check


async def audit(db: AsyncSession, *, organization_id: str | None, actor_user_id: str | None,
                actor_type: str, action: str, entity_type: str = "", entity_id: str | None = None,
                detail: dict | None = None) -> None:
    from app.db.models import AuditEvent

    db.add(AuditEvent(
        organization_id=organization_id, actor_user_id=actor_user_id,
        actor_type=actor_type, action=action, entity_type=entity_type,
        entity_id=entity_id, detail=detail or {},
    ))
