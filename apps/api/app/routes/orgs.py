from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, audit, get_principal, require_role
from app.core.security import hash_password
from app.db.models import Membership, Organization, User, Workspace
from app.db.session import get_db

router = APIRouter(prefix="/org", tags=["organization"])

ROLES = {"OWNER", "ADMIN", "SUPPORT_MANAGER", "SUPPORT_AGENT", "VIEWER"}


@router.get("")
async def get_org(principal: Principal = Depends(get_principal), db: AsyncSession = Depends(get_db)):
    org = await db.get(Organization, principal.organization_id)
    return {"id": org.id, "name": org.name, "slug": org.slug, "status": org.status, "settings": org.settings}


class WorkspaceIn(BaseModel):
    name: str
    slug: str


@router.get("/workspaces")
async def list_workspaces(principal: Principal = Depends(get_principal), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(Workspace).where(
        Workspace.organization_id == principal.organization_id))).scalars().all()
    return [{"id": w.id, "name": w.name, "slug": w.slug} for w in rows]


@router.post("/workspaces", status_code=201)
async def create_workspace(body: WorkspaceIn, principal: Principal = Depends(require_role("ADMIN")),
                           db: AsyncSession = Depends(get_db)):
    ws = Workspace(organization_id=principal.organization_id, name=body.name, slug=body.slug)
    db.add(ws)
    await audit(db, organization_id=principal.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="workspace.created", entity_type="workspace", entity_id=None)
    await db.commit()
    await db.refresh(ws)
    return {"id": ws.id, "name": ws.name, "slug": ws.slug}


class InviteIn(BaseModel):
    email: EmailStr
    role: str = "SUPPORT_AGENT"
    display_name: str = ""


@router.get("/members")
async def list_members(principal: Principal = Depends(get_principal), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(
        select(Membership, User).join(User, User.id == Membership.user_id)
        .where(Membership.organization_id == principal.organization_id))).all()
    return [{"membership_id": m.id, "user_id": u.id, "email": u.email,
             "display_name": u.display_name, "role": m.role} for m, u in rows]


@router.post("/members/invite", status_code=201)
async def invite_member(body: InviteIn, principal: Principal = Depends(require_role("ADMIN")),
                        db: AsyncSession = Depends(get_db)):
    if body.role not in ROLES:
        raise HTTPException(422, f"Invalid role. Allowed: {sorted(ROLES)}")
    if body.role == "OWNER" and principal.primary_role != "OWNER":
        raise HTTPException(403, "Only an OWNER can grant OWNER")
    email = body.email.lower()
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None:
        user = User(email=email, password_hash=hash_password(secrets.token_urlsafe(32)),
                    display_name=body.display_name or email.split("@")[0])
        db.add(user)
        await db.flush()
    existing = (await db.execute(select(Membership).where(
        Membership.organization_id == principal.organization_id,
        Membership.user_id == user.id))).scalar_one_or_none()
    if existing:
        raise HTTPException(409, "User is already a member")
    m = Membership(organization_id=principal.organization_id, user_id=user.id, role=body.role)
    db.add(m)
    await audit(db, organization_id=principal.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="member.invited", entity_type="membership",
                detail={"email": email, "role": body.role})
    await db.commit()
    await db.refresh(m)
    return {"membership_id": m.id, "user_id": user.id, "email": email, "role": body.role}


class RoleIn(BaseModel):
    role: str


@router.patch("/members/{membership_id}")
async def update_role(membership_id: str, body: RoleIn,
                      principal: Principal = Depends(require_role("ADMIN")),
                      db: AsyncSession = Depends(get_db)):
    if body.role not in ROLES:
        raise HTTPException(422, "Invalid role")
    m = (await db.execute(select(Membership).where(
        Membership.id == membership_id,
        Membership.organization_id == principal.organization_id))).scalar_one_or_none()
    if m is None:
        raise HTTPException(404, "Membership not found")
    if m.role == "OWNER" and body.role != "OWNER" and principal.primary_role != "OWNER":
        raise HTTPException(403, "Only an OWNER can change an OWNER membership")
    m.role = body.role
    await audit(db, organization_id=principal.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="member.role_changed", entity_type="membership",
                entity_id=m.id, detail={"new_role": body.role})
    await db.commit()
    return {"membership_id": m.id, "role": m.role}
