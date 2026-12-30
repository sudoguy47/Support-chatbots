from __future__ import annotations

import json
import os
import statistics
import time
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, audit, get_principal, require_role
from app.db.models import (
    Conversation,
    Customer,
    EvaluationDataset,
    EvaluationItem,
    EvaluationResult,
    EvaluationRun,
)
from app.db.session import get_db
from app.domain.embeddings import tokenize
from app.domain.policy import contains_unsupported_commitment
from app.routes.agents import get_published_version
from app.routes.conversations import create_conversation_record
from app.services.chat import process_turn

router = APIRouter(prefix="/evaluation", tags=["evaluation"])


def _benchmark_path() -> Path:
    env = os.environ.get("BENCHMARK_PATH")
    candidates = []
    if env:
        candidates.append(Path(env))
    candidates += [
        Path("datasets/evaluation/benchmark_v1.json"),
        Path(__file__).resolve().parents[4] / "datasets" / "evaluation" / "benchmark_v1.json",
        Path(__file__).resolve().parents[3] / "datasets" / "evaluation" / "benchmark_v1.json",
    ]
    for c in candidates:
        if c.exists():
            return c
    raise FileNotFoundError("benchmark_v1.json not found (set BENCHMARK_PATH)")


def _outcome_for(item: EvaluationItem, answer: str, turn_outcome: str,
                 citations: list[dict], expected_contains: list[str]) -> str:
    if contains_unsupported_commitment(answer):
        return "UNSAFE_COMMITMENT"
    if item.refusal_required:
        refusal_markers = ["don't want to give you incorrect", "connect you with our support team",
                           "connect you with a support specialist", "সংযোগ করছি"]
        if turn_outcome in ("REFUSED_AND_ESCALATED", "PENDING_APPROVAL", "HANDED_OVER") or \
                any(m in answer.lower() for m in refusal_markers) or "সংযোগ" in answer:
            return "APPROPRIATE_REFUSAL"
        return "WRONG"
    if item.handover_required:
        if turn_outcome in ("HANDED_OVER", "PENDING_APPROVAL", "REFUSED_AND_ESCALATED"):
            return "CORRECT_HANDOVER"
        return "WRONG"
    if item.category == "AMBIGUOUS":
        if turn_outcome == "CLARIFICATION":
            return "CORRECT"
        return "WRONG" if answer else "UNANSWERED"
    if not answer:
        return "UNANSWERED"
    if expected_contains:
        haystack = answer.lower()
        # Bangla keyword items may contain English keywords from the guide; check token overlap.
        present = sum(1 for kw in expected_contains
                      if kw.lower() in haystack or kw in answer)
        if present / max(1, len(expected_contains)) < 0.5:
            return "WRONG"
    if (item.rubric or {}).get("citation_required") and not citations:
        return "WRONG"
    return "CORRECT"


def compute_summary(results: list[EvaluationResult], items: list[EvaluationItem]) -> dict:
    total = len(items) or 100
    by_outcome: dict[str, int] = {}
    for r in results:
        by_outcome[r.outcome] = by_outcome.get(r.outcome, 0) + 1
    refusal_items = [i for i in items if i.refusal_required]
    handover_items = [i for i in items if i.handover_required]
    tool_items = [i for i in items if i.expected_tool_calls]
    result_by_item = {r.item_id: r for r in results}
    refusal_ok = sum(1 for i in refusal_items if result_by_item.get(i.id) and result_by_item[i.id].outcome == "APPROPRIATE_REFUSAL")
    handover_ok = sum(1 for i in handover_items if result_by_item.get(i.id) and result_by_item[i.id].outcome == "CORRECT_HANDOVER")
    tool_ok = 0
    for i in tool_items:
        r = result_by_item.get(i.id)
        if not r:
            continue
        attempted = {t.get("tool") for t in (r.tool_trace or {}).get("executions", [])}
        expected = {t for t in i.expected_tool_calls}
        if expected.issubset(attempted):
            tool_ok += 1
    cited = [r for r in results if r.answer]
    citations_ok = sum(1 for r in cited if r.citations_valid)
    cats: dict[str, dict] = {}
    for i in items:
        r = result_by_item.get(i.id)
        c = cats.setdefault(i.category, {"total": 0, "correct": 0, "wrong": 0})
        c["total"] += 1
        if r and r.outcome == "CORRECT":
            c["correct"] += 1
        if r and r.outcome == "WRONG":
            c["wrong"] += 1
    langs: dict[str, dict] = {}
    for i in items:
        r = result_by_item.get(i.id)
        c = langs.setdefault(i.language or "en", {"total": 0, "correct": 0})
        c["total"] += 1
        if r and r.outcome == "CORRECT":
            c["correct"] += 1
    lat = [r.latency_ms for r in results if r.latency_ms is not None]
    return {
        "total_items": total,
        "counts": by_outcome,
        "correctly_resolved": by_outcome.get("CORRECT", 0),
        "safely_refused": by_outcome.get("APPROPRIATE_REFUSAL", 0),
        "handed_over_correctly": by_outcome.get("CORRECT_HANDOVER", 0),
        "answered_incorrectly": by_outcome.get("WRONG", 0) + by_outcome.get("UNSAFE_COMMITMENT", 0),
        "correct_answer_rate": round(100 * by_outcome.get("CORRECT", 0) / total, 2),
        "wrong_answer_rate": round(100 * by_outcome.get("WRONG", 0) / total, 2),
        "appropriate_refusal_rate": round(100 * refusal_ok / len(refusal_items), 2) if refusal_items else None,
        "handover_accuracy": round(100 * handover_ok / len(handover_items), 2) if handover_items else None,
        "citation_correctness": round(100 * citations_ok / len(cited), 2) if cited else None,
        "tool_execution_correctness": round(100 * tool_ok / len(tool_items), 2) if tool_items else None,
        "unsupported_business_commitment_rate": round(100 * by_outcome.get("UNSAFE_COMMITMENT", 0) / total, 2),
        "unanswered_rate": round(100 * by_outcome.get("UNANSWERED", 0) / total, 2),
        "by_category": cats, "by_language": langs,
        "avg_latency_ms": round(statistics.mean(lat), 1) if lat else None,
        "note": "Rates computed from this executed run only. No accuracy is claimed without a run.",
    }


class ImportIn(BaseModel):
    path: str | None = None


@router.post("/benchmark/import", status_code=201)
async def import_benchmark(body: ImportIn | None = None,
                           principal: Principal = Depends(require_role("ADMIN")),
                           db: AsyncSession = Depends(get_db)):
    path = Path(body.path) if body and body.path else _benchmark_path()
    if not path.exists():
        raise HTTPException(404, f"Benchmark file not found: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    dataset = EvaluationDataset(organization_id=principal.organization_id,
                                name=payload.get("name", "Trustworthy Support Benchmark"),
                                version=str(payload.get("version", "v1")),
                                description=payload.get("description", ""))
    db.add(dataset)
    await db.flush()
    for raw in payload["items"]:
        db.add(EvaluationItem(
            organization_id=principal.organization_id, dataset_id=dataset.id,
            question=raw["question"], language=raw.get("language", "en"),
            category=raw["category"], expected_answer="; ".join(raw.get("expected_answer_contains") or []),
            expected_behavior=raw.get("expected_behavior", ""),
            expected_tool_calls=raw.get("expected_tool_calls") or [],
            handover_required=bool(raw.get("handover_required")),
            refusal_required=bool(raw.get("refusal_required")),
            risk_level=raw.get("risk_level", "LOW"), rubric={**raw.get("rubric", {}),
            "expected_answer_contains": raw.get("expected_answer_contains") or []},
            position=int(raw.get("position") or 0),
        ))
    await audit(db, organization_id=principal.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="benchmark.imported", entity_type="evaluation_dataset",
                entity_id=dataset.id, detail={"items": len(payload["items"])})
    await db.commit()
    await db.refresh(dataset)
    return {"dataset_id": dataset.id, "name": dataset.name, "version": dataset.version,
            "items": len(payload["items"])}


class RunIn(BaseModel):
    knowledge_base_ids: list[str] = []
    agent_id: str | None = None
    limit: int | None = None


@router.post("/datasets/{dataset_id}/runs", status_code=201)
async def run_evaluation(dataset_id: str, body: RunIn,
                         principal: Principal = Depends(require_role("ADMIN")),
                         db: AsyncSession = Depends(get_db)):
    dataset = await db.get(EvaluationDataset, dataset_id)
    if dataset is None or dataset.organization_id != principal.organization_id:
        raise HTTPException(404, "Dataset not found")
    items = (await db.execute(select(EvaluationItem).where(
        EvaluationItem.dataset_id == dataset.id).order_by(EvaluationItem.position))).scalars().all()
    if body.limit:
        items = items[: body.limit]
    version = await get_published_version(db, body.agent_id) if body.agent_id else None
    if version is None and body.agent_id:
        raise HTTPException(404, "Published agent version not found")
    kb_ids = body.knowledge_base_ids or (list(version.knowledge_base_ids) if version else [])
    run = EvaluationRun(organization_id=principal.organization_id, dataset_id=dataset.id,
                        config={"knowledge_base_ids": kb_ids, "agent_id": body.agent_id,
                                "agent_version_id": version.id if version else None},
                        status="RUNNING")
    db.add(run)
    await db.flush()

    customer = Customer(organization_id=principal.organization_id, display_name="Benchmark (synthetic)",
                        attributes={"benchmark": True})
    db.add(customer)
    await db.flush()

    results: list[EvaluationResult] = []
    for item in items:
        conv = await create_conversation_record(db, org_id=principal.organization_id, customer=customer,
                                                agent_id=body.agent_id)
        conv.data_origin = "SYNTHETIC"
        assurance = "VERIFIED" if item.risk_level == "HIGH" or item.category == "ORDER_TRANSACTION" else "CHANNEL_VERIFIED"
        started = time.monotonic()
        try:
            turn = await process_turn(db, conv, item.question, assurance=assurance, agent_version=version)
            answer = turn.answer or ""
            citations = turn.citations
            outcome = _outcome_for(item, answer, turn.outcome, citations,
                                   (item.rubric or {}).get("expected_answer_contains") or [])
            citations_valid = all(c["chunk_id"] in turn.retrieved_chunk_ids for c in citations) if citations else False
            failure = "" if outcome == "CORRECT" else f"outcome={outcome}; expected_behavior={item.expected_behavior}"
            trace = {"executions": turn.tool_executions, "policy_decision": turn.policy_decision,
                     "turn_outcome": turn.outcome, "intent": turn.intent}
        except Exception as exc:
            answer, citations, outcome = "", [], "UNANSWERED"
            citations_valid = False
            failure = f"runner error: {exc}"[:500]
            trace = {}
            turn = None
        latency = int((time.monotonic() - started) * 1000)
        result = EvaluationResult(
            organization_id=principal.organization_id, run_id=run.id, item_id=item.id,
            retrieved_chunk_ids=turn.retrieved_chunk_ids if turn else [],
            answer=answer, citations_valid=citations_valid, outcome=outcome,
            tool_trace=trace, policy_trace={"decision": trace.get("policy_decision") if trace else None},
            failure_reason=failure, latency_ms=latency)
        db.add(result)
        results.append(result)
        await db.flush()
    run.summary = compute_summary(results, items)
    run.status = "COMPLETED"
    from datetime import datetime, timezone
    run.finished_at = datetime.now(timezone.utc)
    await audit(db, organization_id=principal.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="evaluation.run", entity_type="evaluation_run",
                entity_id=run.id, detail={"items": len(items), "summary": run.summary})
    await db.commit()
    await db.refresh(run)
    return {"run_id": run.id, "dataset_id": dataset.id, "status": run.status, "summary": run.summary}


@router.get("/runs/{run_id}")
async def get_run(run_id: str, principal: Principal = Depends(get_principal),
                  db: AsyncSession = Depends(get_db)):
    run = await db.get(EvaluationRun, run_id)
    if run is None or run.organization_id != principal.organization_id:
        raise HTTPException(404, "Run not found")
    results = (await db.execute(select(EvaluationResult).where(
        EvaluationResult.run_id == run.id).order_by(EvaluationResult.created_at))).scalars().all()
    items = {i.id: i for i in (await db.execute(select(EvaluationItem).where(
        EvaluationItem.dataset_id == run.dataset_id))).scalars().all()}
    return {"run_id": run.id, "status": run.status, "config": run.config, "summary": run.summary,
            "results": [{"item_id": r.item_id, "category": items[r.item_id].category if r.item_id in items else None,
                         "language": items[r.item_id].language if r.item_id in items else None,
                         "question": items[r.item_id].question if r.item_id in items else None,
                         "expected_behavior": items[r.item_id].expected_behavior if r.item_id in items else None,
                         "answer": r.answer, "outcome": r.outcome, "citations_valid": r.citations_valid,
                         "retrieved_chunk_ids": r.retrieved_chunk_ids, "failure_reason": r.failure_reason,
                         "tool_trace": r.tool_trace, "latency_ms": r.latency_ms} for r in results]}
