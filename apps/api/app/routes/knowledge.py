from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import Principal, audit, get_principal, require_role
from app.db.models import Document, DocumentChunk, KnowledgeBase, KnowledgeSource
from app.db.session import get_db, get_session_factory
from app.domain.embeddings import embedding_profile_id
from app.domain.retrieval import retrieve
from app.services.knowledge import delete_document, fetch_url, ingest_bytes

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


def _kb_out(kb: KnowledgeBase) -> dict:
    return {"id": kb.id, "name": kb.name, "description": kb.description,
            "embedding_profile_id": kb.embedding_profile_id, "retrieval_config": kb.retrieval_config}


def _doc_out(d: Document) -> dict:
    return {"id": d.id, "knowledge_base_id": d.knowledge_base_id, "title": d.title,
            "mime_type": d.mime_type, "status": d.status, "error_detail": d.error_detail,
            "page_count": d.page_count, "metadata": d.metadata_, "created_at": d.created_at}


class KBIn(BaseModel):
    name: str
    description: str = ""
    retrieval_config: dict = {}


@router.post("/bases", status_code=201)
async def create_kb(body: KBIn, principal: Principal = Depends(require_role("ADMIN")),
                    db: AsyncSession = Depends(get_db)):
    kb = KnowledgeBase(organization_id=principal.organization_id, name=body.name,
                       description=body.description, embedding_profile_id=embedding_profile_id(),
                       retrieval_config=body.retrieval_config)
    db.add(kb)
    await audit(db, organization_id=principal.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="knowledge_base.created", entity_type="knowledge_base")
    await db.commit()
    await db.refresh(kb)
    return _kb_out(kb)


@router.get("/bases")
async def list_kbs(principal: Principal = Depends(get_principal), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(KnowledgeBase).where(
        KnowledgeBase.organization_id == principal.organization_id))).scalars().all()
    return [_kb_out(k) for k in rows]


async def _run_ingestion(org_id: str, kb_id: str, filename: str, mime: str, data: bytes, title: str):
    factory = get_session_factory()
    async with factory() as db:
        doc = await ingest_bytes(db, org_id=org_id, kb_id=kb_id, filename=filename,
                                 mime=mime, data=data, title=title)
        await db.commit()
        return doc.id


@router.post("/bases/{kb_id}/documents/upload", status_code=201)
async def upload_document(kb_id: str, background: BackgroundTasks,
                          file: UploadFile = File(...),
                          title: str = Form(""),
                          principal: Principal = Depends(require_role("ADMIN")),
                          db: AsyncSession = Depends(get_db)):
    kb = await db.get(KnowledgeBase, kb_id)
    if kb is None or kb.organization_id != principal.organization_id:
        raise HTTPException(404, "Knowledge base not found")
    data = await file.read()
    if len(data) > 25_000_000:
        raise HTTPException(413, "File exceeds 25MB limit")
    # Basic content sniffing (audit F-07): reject executables disguised as uploads.
    _allowed_ext = {".pdf", ".docx", ".xlsx", ".pptx", ".txt", ".md", ".html", ".htm",
                    ".csv", ".json", ".png", ".jpg", ".jpeg", ".webp"}
    _ext = "." + (file.filename or "").rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else ""
    if _ext not in _allowed_ext:
        raise HTTPException(422, f"File type {_ext or '(none)'} is not allowed")
    if data[:2] == b"MZ" or data[:4] == b"\x7fELF":
        raise HTTPException(422, "Executable content is not allowed")
    doc = await ingest_bytes(db, org_id=principal.organization_id, kb_id=kb_id,
                             filename=file.filename or "upload", mime=file.content_type or "",
                             data=data, title=title)
    await audit(db, organization_id=principal.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="document.uploaded", entity_type="document", entity_id=doc.id)
    await db.commit()
    await db.refresh(doc)
    return _doc_out(doc)


class TextDocIn(BaseModel):
    title: str
    text: str
    mime_type: str = "text/markdown"


@router.post("/bases/{kb_id}/documents/text", status_code=201)
async def create_text_document(kb_id: str, body: TextDocIn,
                               principal: Principal = Depends(require_role("ADMIN")),
                               db: AsyncSession = Depends(get_db)):
    kb = await db.get(KnowledgeBase, kb_id)
    if kb is None or kb.organization_id != principal.organization_id:
        raise HTTPException(404, "Knowledge base not found")
    doc = await ingest_bytes(db, org_id=principal.organization_id, kb_id=kb_id,
                             filename=body.title, mime=body.mime_type,
                             data=body.text.encode("utf-8"), title=body.title)
    await db.commit()
    await db.refresh(doc)
    return _doc_out(doc)


class UrlIn(BaseModel):
    url: str
    title: str = ""


@router.post("/bases/{kb_id}/documents/url", status_code=201)
async def create_url_document(kb_id: str, body: UrlIn,
                              principal: Principal = Depends(require_role("ADMIN")),
                              db: AsyncSession = Depends(get_db)):
    kb = await db.get(KnowledgeBase, kb_id)
    if kb is None or kb.organization_id != principal.organization_id:
        raise HTTPException(404, "Knowledge base not found")
    try:
        data, ctype = await fetch_url(body.url)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except Exception as exc:
        raise HTTPException(502, f"Failed to fetch URL: {exc}")
    source = KnowledgeSource(organization_id=principal.organization_id, knowledge_base_id=kb_id,
                             kind="URL", config={"url": body.url})
    db.add(source)
    await db.flush()
    doc = await ingest_bytes(db, org_id=principal.organization_id, kb_id=kb_id,
                             filename=body.url.rsplit("/", 1)[-1] or "page.html", mime=ctype,
                             data=data, title=body.title or body.url, source_id=source.id)
    await db.commit()
    await db.refresh(doc)
    return _doc_out(doc)


@router.get("/bases/{kb_id}/documents")
async def list_documents(kb_id: str, principal: Principal = Depends(get_principal),
                         db: AsyncSession = Depends(get_db)):
    kb = await db.get(KnowledgeBase, kb_id)
    if kb is None or kb.organization_id != principal.organization_id:
        raise HTTPException(404, "Knowledge base not found")
    rows = (await db.execute(select(Document).where(
        Document.knowledge_base_id == kb_id, Document.organization_id == principal.organization_id)
        .order_by(Document.created_at.desc()))).scalars().all()
    return [_doc_out(d) for d in rows]


@router.get("/documents/{document_id}")
async def get_document(document_id: str, principal: Principal = Depends(get_principal),
                       db: AsyncSession = Depends(get_db)):
    doc = await db.get(Document, document_id)
    if doc is None or doc.organization_id != principal.organization_id:
        raise HTTPException(404, "Document not found")
    chunks = (await db.execute(select(DocumentChunk).where(
        DocumentChunk.document_id == doc.id).order_by(DocumentChunk.chunk_index))).scalars().all()
    out = _doc_out(doc)
    out["extracted_preview"] = (doc.extracted_text or "")[:4000]
    out["chunks"] = [{"id": c.id, "chunk_index": c.chunk_index, "section_path": c.section_path,
                      "page_start": c.page_start, "is_parent": c.is_parent,
                      "text_preview": c.text[:300]} for c in chunks]
    return out


@router.delete("/documents/{document_id}")
async def delete_doc(document_id: str, principal: Principal = Depends(require_role("ADMIN")),
                     db: AsyncSession = Depends(get_db)):
    doc = await db.get(Document, document_id)
    if doc is None or doc.organization_id != principal.organization_id:
        raise HTTPException(404, "Document not found")
    await delete_document(db, org_id=principal.organization_id, doc=doc)
    await audit(db, organization_id=principal.organization_id, actor_user_id=principal.user_id,
                actor_type="USER", action="document.deleted", entity_type="document", entity_id=document_id)
    await db.commit()
    return {"deleted": document_id}


class PlaygroundIn(BaseModel):
    knowledge_base_ids: list[str]
    question: str
    top_k: int = 5


@router.post("/playground")
async def playground(body: PlaygroundIn, principal: Principal = Depends(get_principal),
                     db: AsyncSession = Depends(get_db)):
    result = await retrieve(db, organization_id=principal.organization_id,
                            knowledge_base_ids=body.knowledge_base_ids,
                            query=body.question, top_k=body.top_k)
    return {"engine": result.engine, "conflict": result.conflict, "trace": result.trace,
            "chunks": [{"chunk_id": c.chunk_id, "document_id": c.document_id,
                        "document_title": c.document_title, "score": c.score,
                        "section_path": c.section_path, "page_start": c.page_start,
                        "text": c.text[:1200], "dense_rank": c.dense_rank,
                        "sparse_rank": c.sparse_rank} for c in result.chunks]}
