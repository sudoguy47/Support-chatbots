"""Ingestion pipeline: extract -> chunk -> embed -> index (RAG §4.1).

Runs inline for API/tests; the Temporal worker activity calls the same
service functions in docker deployments (app/worker.py).
"""

from __future__ import annotations

import hashlib
import ipaddress
import os
import socket
from pathlib import Path
from urllib.parse import urlparse

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import Document, DocumentChunk, IngestionJob, KnowledgeBase
from app.domain.chunking import chunk_document
from app.domain.embeddings import get_embedding_provider
from app.domain.extraction import extract_bytes
from app.domain.retrieval import index_chunks_qdrant


def _store_object(org_id: str, doc_id: str, filename: str, data: bytes) -> str:
    base = Path(os.environ.get("OBJECT_STORE_DIR", "data/objects"))
    safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in filename)[:120] or "upload"
    key = f"{org_id}/{doc_id}/{safe}"
    path = base / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return key


def _guard_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Only http(s) URLs are allowed")
    host = parsed.hostname
    try:
        ip = socket.gethostbyname(host)
    except Exception as exc:
        raise ValueError(f"Cannot resolve host: {exc}")
    addr = ipaddress.ip_address(ip)
    if addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved:
        raise ValueError("URL resolves to a non-public address (SSRF guard)")


async def fetch_url(url: str, max_bytes: int = 5_000_000) -> tuple[bytes, str]:
    # Redirects are followed MANUALLY with the SSRF guard re-applied to every hop
    # (audit F-04: auto-redirects would let a public URL bounce to 169.254.x/metadata).
    from urllib.parse import urljoin

    current = url
    async with httpx.AsyncClient(timeout=20, follow_redirects=False) as client:
        for _ in range(6):
            _guard_url(current)
            resp = await client.get(current, headers={"User-Agent": "support-platform-ingestion/0.1"})
            if resp.status_code in (301, 302, 303, 307, 308):
                location = resp.headers.get("location")
                if not location:
                    raise ValueError("Redirect without Location header")
                current = urljoin(current, location)
                continue
            resp.raise_for_status()
            return resp.content[:max_bytes], resp.headers.get("content-type", "text/html")
    raise ValueError("Too many redirects")


async def ingest_bytes(
    db: AsyncSession, *, org_id: str, kb_id: str, filename: str, mime: str,
    data: bytes, title: str = "", source_id: str | None = None,
) -> Document:
    kb = (await db.execute(select(KnowledgeBase).where(
        KnowledgeBase.id == kb_id, KnowledgeBase.organization_id == org_id))).scalar_one_or_none()
    doc = Document(organization_id=org_id, knowledge_base_id=kb_id, source_id=source_id,
                   title=title or filename, mime_type=mime or "application/octet-stream",
                   content_hash=hashlib.sha256(data).hexdigest(), status="EXTRACTING")
    db.add(doc)
    await db.flush()
    doc.object_key = _store_object(org_id, doc.id, filename, data)
    job = IngestionJob(organization_id=org_id, document_id=doc.id, kind="INGEST", status="RUNNING")
    db.add(job)
    await db.flush()
    try:
        extracted = extract_bytes(data, filename, mime)
        doc.extracted_text = extracted.text
        doc.page_count = extracted.page_count
        doc.metadata_ = {"extraction_provenance": extracted.provenance}
        doc.status = "CHUNKING"
        leaves, parents = chunk_document(extracted)
        # parents first (leaves reference them)
        parent_rows = []
        for p in parents:
            row = DocumentChunk(
                organization_id=org_id, knowledge_base_id=kb_id, document_id=doc.id,
                chunk_index=-1, section_path=p["section_path"], page_start=p.get("page_start"),
                page_end=p.get("page_start"), text=p["text"], token_count=p["token_count"],
                content_hash=p["content_hash"], is_parent=True, metadata_={"parent": True},
            )
            db.add(row)
            parent_rows.append(row)
        await db.flush()
        provider = get_embedding_provider()
        leaf_rows = []
        for leaf in leaves:
            parent_row = parent_rows[leaf["parent_index"]] if leaf.get("parent_index") is not None else None
            row = DocumentChunk(
                organization_id=org_id, knowledge_base_id=kb_id, document_id=doc.id,
                chunk_index=leaf["chunk_index"], parent_chunk_id=parent_row.id if parent_row else None,
                section_path=leaf["section_path"], page_start=leaf.get("page_start"),
                page_end=leaf.get("page_start"), text=leaf["text"],
                token_count=leaf["token_count"], content_hash=leaf["content_hash"],
                is_parent=False, metadata_={},
            )
            db.add(row)
            leaf_rows.append((row, leaf))
        await db.flush()
        vectors = provider.embed([leaf["text"] for _, leaf in leaf_rows]) if leaf_rows else []
        meta = []
        for (row, _leaf), vec in zip(leaf_rows, vectors):
            row.qdrant_point_id = row.id
            meta.append({"id": row.id, "text": row.text, "organization_id": org_id,
                         "knowledge_base_id": kb_id, "document_id": doc.id,
                         "chunk_id": row.id, "section_path": row.section_path,
                         "page_start": row.page_start, "is_parent": False})
        indexed_qdrant = await index_chunks_qdrant(meta, vectors) if meta else False
        doc.metadata_ = {**doc.metadata_, "qdrant_indexed": indexed_qdrant,
                         "chunk_count": len(leaf_rows), "provider": provider.name}
        doc.status = "READY"
        job.status = "SUCCEEDED"
        from datetime import datetime, timezone
        job.finished_at = datetime.now(timezone.utc)
    except Exception as exc:
        doc.status = "FAILED"
        doc.error_detail = str(exc)[:2000]
        job.status = "FAILED"
        job.error_detail = str(exc)[:2000]
        from datetime import datetime, timezone
        job.finished_at = datetime.now(timezone.utc)
    await db.flush()
    return doc


async def delete_document(db: AsyncSession, *, org_id: str, doc: Document) -> None:
    await db.execute(delete(DocumentChunk).where(
        DocumentChunk.document_id == doc.id, DocumentChunk.organization_id == org_id))
    # Qdrant points: best-effort delete (Postgres tombstone is authoritative);
    # retrieval filters by Postgres-hydrated ids, so stale points cannot leak text.
    s = get_settings()
    if s.qdrant_url:
        try:
            from qdrant_client import QdrantClient, models
            client = QdrantClient(url=s.qdrant_url, timeout=10)
            client.delete(collection_name="chunks_v1", points_selector=models.FilterSelector(
                filter=models.Filter(must=[models.FieldCondition(
                    key="document_id", match=models.MatchValue(value=doc.id))])))
        except Exception:
            pass
    await db.delete(doc)
    await db.flush()
