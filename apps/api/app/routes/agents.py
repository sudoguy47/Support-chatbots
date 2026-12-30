from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, audit, get_principal, require_role
from app.db.models import Agent, AgentVersion
from app.db.session import get_db

router = APIRouter(prefix="/agents", tags=["agents"])
TONES = {"PROFESSIONAL", "FRIENDLY", "EMPATHETIC", "CONCISE", "FORMAL", "BRAND"}
ENGINES = {"NATIVE", "BOTPRESS", "VOICEFLOW"}


class AgentIn(BaseModel):
    name: str
    description: str = ""
    engine: str = "NATIVE"
    workspace_id: str | None = None


class VersionIn(BaseModel):
    system_instructions: str = ""
    engine_config: dict = {}
    llm_provider: str = "local"
    llm_model: str = ""
    temperature: float = 0.2
    primary_language: str = "en"
    supported_languages: list[str] = ["en", "bn"]
    tone: str = "PROFESSIONAL"
    brand_tone_config: dict = {}
    knowledge_base_ids: list[str] = []
    tool_ids: list[str] = []
    retrieval_config: dict = {}
    handoff_policy: dict = {}
    refusal_policy: dict = {}
    safety_rules: dict = {}


def _version_out(v: AgentVersion) -> dict:
    return {
        "id": v.id, "agent_id": v.agent_id, "version": v.version,
        "system_instructions": v.system_instructions, "engine_config": v.engine_config,
        "llm_provider": v.llm_provider, "llm_model": v.llm_model, "temperature": v.temperature,
        "primary_language": v.primary_language, "supported_languages": v.supported_languages,
        "tone": v.tone, "brand_tone_config": v.brand_tone_config,
        "knowledge_base_ids": v.knowledge_base_ids, "tool_ids": v.tool_ids,
        "retrieval_config": v.retrieval_config, "handoff_policy": v.handoff_policy,
        "refusal_policy": v.refusal_policy, "safety_rules": v.safety_rules, "created_at": v.created_at,
    }


@router.post("", status_code=201)
async def create_agent(body: AgentIn, principal: Principal = Depends(require_role("ADMIN")),
                       db: AsyncSession = Depends(get_db)):
    if body.engine not in ENGINES:
        raise HTTPException(422, f"Invalid engine. Allowed: {sorted(ENGINES)}")
    agent = Agent(organization_id=principal.organization_id, workspace_id=body.workspace_id,
                  name=body.name, description=body.description, engine=body.engine, status="DRAFT")
    db.add(agent)
    await audit(db, organization_id=principal.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="agent.created", entity_type="agent")
    await db.commit()
    await db.refresh(agent)
    return {"id": agent.id, "name": agent.name, "engine": agent.engine, "status": agent.status}


@router.get("")
async def list_agents(principal: Principal = Depends(get_principal), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(Agent).where(
        Agent.organization_id == principal.organization_id).order_by(Agent.created_at.desc()))).scalars().all()
    return [{"id": a.id, "name": a.name, "description": a.description, "engine": a.engine,
             "status": a.status, "published_version_id": a.published_version_id} for a in rows]


@router.get("/{agent_id}")
async def get_agent(agent_id: str, principal: Principal = Depends(get_principal),
                    db: AsyncSession = Depends(get_db)):
    agent = await db.get(Agent, agent_id)
    if agent is None or agent.organization_id != principal.organization_id:
        raise HTTPException(404, "Agent not found")
    versions = (await db.execute(select(AgentVersion).where(AgentVersion.agent_id == agent.id)
                                 .order_by(AgentVersion.version))).scalars().all()
    return {"id": agent.id, "name": agent.name, "description": agent.description, "engine": agent.engine,
            "status": agent.status, "published_version_id": agent.published_version_id,
            "versions": [_version_out(v) for v in versions]}


@router.post("/{agent_id}/versions", status_code=201)
async def create_version(agent_id: str, body: VersionIn,
                         principal: Principal = Depends(require_role("ADMIN")),
                         db: AsyncSession = Depends(get_db)):
    agent = await db.get(Agent, agent_id)
    if agent is None or agent.organization_id != principal.organization_id:
        raise HTTPException(404, "Agent not found")
    if body.tone not in TONES:
        raise HTTPException(422, f"Invalid tone. Allowed: {sorted(TONES)}")
    if body.tone == "BRAND" and not body.brand_tone_config:
        raise HTTPException(422, "BRAND tone requires brand_tone_config")
    latest = (await db.execute(select(AgentVersion.version).where(AgentVersion.agent_id == agent.id)
                               .order_by(AgentVersion.version.desc()).limit(1))).scalar_one_or_none() or 0
    v = AgentVersion(
        organization_id=principal.organization_id, agent_id=agent.id, version=latest + 1,
        system_instructions=body.system_instructions, engine_config=body.engine_config,
        llm_provider=body.llm_provider, llm_model=body.llm_model, temperature=body.temperature,
        primary_language=body.primary_language, supported_languages=body.supported_languages,
        tone=body.tone, brand_tone_config=body.brand_tone_config,
        knowledge_base_ids=body.knowledge_base_ids, tool_ids=body.tool_ids,
        retrieval_config=body.retrieval_config, handoff_policy=body.handoff_policy,
        refusal_policy=body.refusal_policy, safety_rules=body.safety_rules,
        created_by=principal.user_id,
    )
    db.add(v)
    await audit(db, organization_id=principal.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="agent.version_created", entity_type="agent",
                entity_id=agent.id, detail={"version": v.version})
    await db.commit()
    await db.refresh(v)
    return _version_out(v)


@router.post("/{agent_id}/publish")
async def publish(agent_id: str, principal: Principal = Depends(require_role("ADMIN")),
                  db: AsyncSession = Depends(get_db)):
    agent = await db.get(Agent, agent_id)
    if agent is None or agent.organization_id != principal.organization_id:
        raise HTTPException(404, "Agent not found")
    latest = (await db.execute(select(AgentVersion).where(AgentVersion.agent_id == agent.id)
                               .order_by(AgentVersion.version.desc()).limit(1))).scalars().first()
    if latest is None:
        raise HTTPException(422, "Agent has no versions to publish")
    agent.published_version_id = latest.id
    agent.status = "PUBLISHED"
    widget_key = secrets.token_urlsafe(24)
    from app.core.security import hash_refresh_token
    cfg = dict(latest.engine_config or {})
    cfg["widget_key_hash"] = hash_refresh_token(widget_key)
    latest.engine_config = cfg
    await audit(db, organization_id=principal.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="agent.published", entity_type="agent",
                entity_id=agent.id, detail={"version": latest.version})
    await db.commit()
    return {"id": agent.id, "status": agent.status, "published_version_id": latest.id,
            "version": latest.version, "widget_key": widget_key}


async def get_published_version(db: AsyncSession, agent_id: str) -> AgentVersion | None:
    agent = await db.get(Agent, agent_id)
    if agent is None or not agent.published_version_id:
        return None
    return await db.get(AgentVersion, agent.published_version_id)
