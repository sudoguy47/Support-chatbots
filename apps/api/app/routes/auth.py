from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.deps import Principal, audit, get_principal
from app.core.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    verify_password,
)
from app.db.models import Membership, Organization, Policy, RefreshToken, User, Workspace
from app.db.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    display_name: str = ""
    organization_name: str = Field(min_length=1)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user_id: str
    organization_id: str
    role: str


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "org"


async def _issue_tokens(db: AsyncSession, user: User, membership: Membership) -> TokenResponse:
    access = create_access_token(user_id=user.id, organization_id=membership.organization_id,
                                 roles=[membership.role])
    raw_refresh, hashed = new_refresh_token()
    s = get_settings()
    db.add(RefreshToken(user_id=user.id, token_hash=hashed,
                        expires_at=datetime.now(timezone.utc) + timedelta(days=s.jwt_refresh_ttl_days)))
    user.last_login_at = datetime.now(timezone.utc)
    await db.flush()
    return TokenResponse(access_token=access, refresh_token=raw_refresh, user_id=user.id,
                         organization_id=membership.organization_id, role=membership.role)


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
    existing = (await db.execute(select(User).where(User.email == req.email.lower()))).scalar_one_or_none()
    if existing:
        raise HTTPException(409, "An account with this email already exists")
    org = Organization(name=req.organization_name, slug=_slugify(req.organization_name))
    # Ensure slug unique-ish by suffixing on collision
    base_slug = org.slug
    n = 1
    while (await db.execute(select(Organization).where(Organization.slug == org.slug))).scalar_one_or_none():
        n += 1
        org.slug = f"{base_slug}-{n}"
    db.add(org)
    await db.flush()
    ws = Workspace(organization_id=org.id, name="Support", slug="support")
    db.add(ws)
    user = User(email=req.email.lower(), password_hash=hash_password(req.password),
                display_name=req.display_name or req.email.split("@")[0])
    db.add(user)
    await db.flush()
    membership = Membership(organization_id=org.id, user_id=user.id, role="OWNER")
    db.add(membership)
    db.add(Policy(organization_id=org.id, name="default", version=1, status="ACTIVE",
                  rules={"floor": ["high_risk_requires_human_approval", "no_unverified_commitments"]}))
    await audit(db, organization_id=org.id, actor_user_id=user.id, actor_type="USER",
                action="org.registered", entity_type="organization", entity_id=org.id)
    await db.commit()
    return await _issue_tokens(db, user, membership)


@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    user = (await db.execute(select(User).where(User.email == req.email.lower()))).scalar_one_or_none()
    if user is None or not verify_password(req.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    memberships = (await db.execute(select(Membership).where(Membership.user_id == user.id))).scalars().all()
    if not memberships:
        raise HTTPException(403, "User has no organization membership")
    # v1: primary (first) membership. Multi-org switching: login accepts org via header later.
    tokens = await _issue_tokens(db, user, memberships[0])
    await db.commit()
    return tokens


@router.post("/refresh", response_model=TokenResponse)
async def refresh(req: RefreshRequest, db: AsyncSession = Depends(get_db)):
    hashed = hash_refresh_token(req.refresh_token)
    token_row = (await db.execute(select(RefreshToken).where(RefreshToken.token_hash == hashed))).scalar_one_or_none()
    if token_row is None:
        raise HTTPException(401, "Invalid refresh token")
    if token_row.revoked_at is not None:
        # Reuse of a rotated token: revoke the whole family (defence in depth).
        rows = (await db.execute(select(RefreshToken).where(RefreshToken.user_id == token_row.user_id))).scalars().all()
        for r in rows:
            r.revoked_at = datetime.now(timezone.utc)
        await db.commit()
        raise HTTPException(401, "Refresh token reuse detected; all sessions revoked")
    expires = token_row.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires < datetime.now(timezone.utc):
        raise HTTPException(401, "Refresh token expired")
    user = await db.get(User, token_row.user_id)
    membership = (await db.execute(select(Membership).where(Membership.user_id == user.id))).scalars().first()
    if user is None or membership is None:
        raise HTTPException(401, "User or membership missing")
    raw_refresh, new_hash = new_refresh_token()
    s = get_settings()
    new_row = RefreshToken(user_id=user.id, token_hash=new_hash,
                           expires_at=datetime.now(timezone.utc) + timedelta(days=s.jwt_refresh_ttl_days))
    db.add(new_row)
    await db.flush()
    token_row.revoked_at = datetime.now(timezone.utc)
    token_row.replaced_by = new_row.id
    access = create_access_token(user_id=user.id, organization_id=membership.organization_id,
                                 roles=[membership.role])
    await db.commit()
    return TokenResponse(access_token=access, refresh_token=raw_refresh, user_id=user.id,
                         organization_id=membership.organization_id, role=membership.role)


@router.get("/me")
async def me(principal: Principal = Depends(get_principal), db: AsyncSession = Depends(get_db)):
    user = await db.get(User, principal.user_id)
    org = await db.get(Organization, principal.organization_id)
    return {"user_id": user.id, "email": user.email, "display_name": user.display_name,
            "organization_id": org.id if org else None, "organization_name": org.name if org else None,
            "roles": principal.roles, "assurance": principal.assurance}
