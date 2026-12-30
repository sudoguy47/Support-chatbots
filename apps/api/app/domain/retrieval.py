"""Hybrid retrieval.

Primary path (when QDRANT_URL is set): Qdrant collection with named dense +
sparse vectors, FusionQuery(RRF) over two prefetches, mandatory server-built
org/KB filter. A Postgres cosine fallback (same embeddings) keeps dev/tests
runnable without Docker — the fallback is announced in result metadata,
never silent.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import Document, DocumentChunk
from app.domain.embeddings import get_embedding_provider, tokenize


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_id: str
    document_title: str
    text: str
    score: float
    section_path: str = ""
    page_start: int | None = None
    dense_rank: int | None = None
    sparse_rank: int | None = None


@dataclass
class RetrievalResult:
    chunks: list[RetrievedChunk] = field(default_factory=list)
    engine: str = "postgres-fallback"
    conflict: bool = False
    stale_only: bool = False
    trace: dict = field(default_factory=dict)


STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "what", "when", "where", "who", "how",
    "do", "does", "did", "can", "could", "i", "you", "we", "it", "its", "my", "me", "of",
    "in", "on", "at", "to", "for", "and", "or", "please", "আমার", "আমি", "কী", "কি", "হয়", "হবে",
}


def content_tokens(text: str) -> set[str]:
    return {t for t in tokenize(text) if t not in STOPWORDS and len(t) > 1}


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(x * x for x in b)) or 1.0
    return dot / (na * nb)


def _rrf(rank_lists: list[list[str]], k: int = 60) -> dict[str, float]:
    scores: dict[str, float] = {}
    for lst in rank_lists:
        for i, cid in enumerate(lst):
            scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + i + 1)
    return scores


def _sparse_vector(text: str, idf: dict[str, float]) -> dict[int, float]:
    vec: dict[int, float] = {}
    for tok in tokenize(text):
        idx = abs(hash(tok)) % 100_000
        vec[idx] = vec.get(idx, 0.0) + float(idf.get(tok, 1.0))
    return vec


async def index_chunks_qdrant(chunks_meta: list[dict], vectors: list[list[float]]) -> bool:
    """Best-effort Qdrant upsert (dense + sparse). Returns False if unavailable."""
    s = get_settings()
    if not s.qdrant_url:
        return False
    try:
        from qdrant_client import QdrantClient, models

        client = QdrantClient(url=s.qdrant_url, timeout=10)
        coll = "chunks_v1"
        dim = len(vectors[0]) if vectors else s.embedding_dim
        existing = {c.name for c in client.get_collections().collections}
        if coll not in existing:
            client.create_collection(
                collection_name=coll,
                vectors_config={
                    "dense": models.VectorParams(size=dim, distance=models.Distance.COSINE)
                },
                sparse_vectors_config={
                    "sparse": models.SparseVectorParams(index=models.SparseIndexParams())
                },
            )
        # idf from this batch (approximation; documented simplification for v1)
        from collections import Counter

        df: Counter[str] = Counter()
        for c in chunks_meta:
            df.update(set(tokenize(c["text"])))
        n = max(1, len(chunks_meta))
        idf = {t: math.log(1 + n / (1 + c)) for t, c in df.items()}
        points = []
        for meta, vec in zip(chunks_meta, vectors):
            sv = _sparse_vector(meta["text"], idf)
            points.append(models.PointStruct(
                id=meta["id"],
                payload={k: meta.get(k) for k in
                         ("organization_id", "knowledge_base_id", "document_id",
                          "chunk_id", "section_path", "page_start", "is_parent")},
                vector={"dense": vec, "sparse": models.SparseVector(
                    indices=list(sv.keys()), values=list(sv.values()))},
            ))
        client.upsert(collection_name=coll, points=points)
        return True
    except Exception:
        return False


async def retrieve(
    db: AsyncSession, *, organization_id: str, knowledge_base_ids: list[str],
    query: str, top_k: int = 5, dense_limit: int = 20,
) -> RetrievalResult:
    if not knowledge_base_ids:
        return RetrievalResult(engine="none", trace={"reason": "no knowledge bases configured"})
    provider = get_embedding_provider()
    try:
        qvec = provider.embed([query])[0]
    except Exception as exc:  # embedding provider down -> honest empty result
        return RetrievalResult(engine="error", trace={"error": f"embedding failed: {exc}"})

    result = RetrievalResult()
    # --- Qdrant path ---
    s = get_settings()
    if s.qdrant_url:
        try:
            from qdrant_client import QdrantClient, models

            client = QdrantClient(url=s.qdrant_url, timeout=10)
            flt = models.Filter(must=[
                models.FieldCondition(key="organization_id", match=models.MatchValue(value=organization_id)),
                models.FieldCondition(key="knowledge_base_id", match=models.MatchAny(any=knowledge_base_ids)),
                models.FieldCondition(key="is_parent", match=models.MatchValue(value=False)),
            ])
            q = await _qdrant_search(client, qvec, query, flt, dense_limit, top_k)
            if q is not None:
                result.engine = "qdrant-hybrid-rrf"
                # Hydrate text/titles from Postgres (canonical store).
                ids = [c.chunk_id for c in q]
                if ids:
                    rows = (await db.execute(
                        select(DocumentChunk, Document.title)
                        .join(Document, Document.id == DocumentChunk.document_id)
                        .where(DocumentChunk.id.in_(ids),
                               DocumentChunk.organization_id == organization_id)
                    )).all()
                    meta = {c.id: (c, t) for c, t in rows}
                    hydrated = []
                    for rc in q:
                        if rc.chunk_id in meta:
                            chunk, title = meta[rc.chunk_id]
                            rc.text = chunk.text
                            rc.document_title = title
                            hydrated.append(rc)
                    q = hydrated
                    # RRF fusion scores are rank-based (small values); rescore hydrated
                    # chunks with dense cosine + lexical containment for thresholding,
                    # mirroring the fallback path's fused relevance score.
                    if q:
                        try:
                            _vecs = provider.embed([c.text for c in q])
                            _qtoks = content_tokens(query)
                            for rc, _v in zip(q, _vecs):
                                _ctoks = content_tokens(rc.text)
                                _cont = (len(_qtoks & _ctoks) / max(1, min(len(_qtoks), len(_ctoks))))
                                rc.score = float(max(_cosine(qvec, _v), 0.9 * _cont))
                        except Exception:
                            pass
                result.chunks = q
                result.trace = {"dense_limit": dense_limit, "top_k": top_k}
                _detect_conflict(result, db)
                return result
        except Exception as exc:
            result.trace["qdrant_error"] = str(exc)[:300]

    # --- Postgres fallback (lexical+dense cosine fused with RRF) ---
    rows = (await db.execute(
        select(DocumentChunk, Document.title)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.organization_id == organization_id,
            DocumentChunk.knowledge_base_id.in_(knowledge_base_ids),
            DocumentChunk.is_parent.is_(False),
        )
    )).all()
    if not rows:
        result.engine = "postgres-fallback"
        result.trace = {"reason": "no indexed chunks"}
        return result

    chunks_no_parent = rows
    texts = [c.text for c, _ in chunks_no_parent]
    try:
        vectors = provider.embed(texts)
    except Exception:
        vectors = []
    # TF-IDF cosine over content tokens (the sparse leg in the fallback path):
    # rare query terms (widget, invoice, complaint) dominate, stopwords don't.
    from collections import Counter as _Counter

    chunk_tokens_list = [content_tokens(t) for t in texts]
    _df: _Counter[str] = _Counter()
    for toks in chunk_tokens_list:
        _df.update(toks)
    _n = max(1, len(texts))
    _idf = {t: __import__("math").log(1 + _n / (1 + c)) + 0.5 for t, c in _df.items()}
    q_toks = content_tokens(query)
    q_vec = {t: _idf.get(t, 2.0) for t in q_toks}

    def _tfidf_cosine(toks: set[str]) -> float:
        if not toks or not q_vec:
            return 0.0
        dot = sum(q_vec[t] * _idf.get(t, 2.0) for t in (toks & q_toks))
        nq = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0
        nc = math.sqrt(sum((_idf.get(t, 2.0)) ** 2 for t in toks)) or 1.0
        return dot / (nq * nc)

    dense_scores = []
    for idx, ((chunk, title), vec) in enumerate(zip(chunks_no_parent, vectors)):
        emb_cos = _cosine(qvec, vec) if vec else 0.0
        dense_scores.append((chunk, title, max(emb_cos, _tfidf_cosine(chunk_tokens_list[idx]))))
    dense_sorted = sorted(dense_scores, key=lambda x: -x[2])
    # Sparse/BM25-ish: content-token overlap score (stopwords excluded)
    q_tokens = content_tokens(query) or set(tokenize(query))
    sparse_scores = [(c, t, len(q_tokens & set(tokenize(c.text)))) for c, t, _ in dense_scores]
    sparse_sorted = sorted(sparse_scores, key=lambda x: -x[2])
    fused = _rrf([[c.id for c, _, _ in dense_sorted[:dense_limit]],
                  [c.id for c, _, _ in sparse_sorted[:dense_limit]]])
    # Dense cosine map
    dense_map = {c.id: s_ for c, _, s_ in dense_scores}
    rank_dense = {c.id: i for i, (c, _, _) in enumerate(dense_sorted)}
    rank_sparse = {c.id: i for i, (c, _, _) in enumerate(sparse_sorted)}
    by_id = {c.id: (c, t) for c, t in chunks_no_parent}
    ordered = sorted(fused.items(), key=lambda kv: -kv[1])[:top_k]
    result.engine = "postgres-fallback"
    result.trace = {**result.trace, "dense_limit": dense_limit, "top_k": top_k,
                    "candidate_chunks": len(rows), "fallback": True}
    for cid, fscore in ordered:
        chunk, title = by_id[cid]
        # Fused relevance score for thresholding: dense cosine OR lexical containment
        # (symmetric to the dense+sparse hybrid; with semantic embeddings the dense
        # term dominates, with the dev hash provider lexical containment carries it).
        chunk_tokens = content_tokens(chunk.text)
        containment = (len(q_tokens & chunk_tokens) / max(1, min(len(q_tokens), len(chunk_tokens))))
        fused_score = max(float(dense_map.get(cid, 0.0)), 0.9 * containment)
        result.chunks.append(RetrievedChunk(
            chunk_id=cid, document_id=chunk.document_id, document_title=title,
            text=chunk.text, score=float(fused_score),
            section_path=chunk.section_path, page_start=chunk.page_start,
            dense_rank=rank_dense.get(cid), sparse_rank=rank_sparse.get(cid),
        ))
    _detect_conflict(result, db)
    return result


async def _qdrant_search(client, qvec, query, flt, dense_limit, top_k):
    from qdrant_client import models

    # Sparse leg: a real sparse VECTOR (indices/values), matching how points were
    # indexed (TextQuery would target a payload full-text index, which we don't use).
    q_sparse = _sparse_vector(query, {})
    sparse_query = models.SparseVector(indices=list(q_sparse.keys()), values=list(q_sparse.values()))
    try:
        resp = client.query_points(
            collection_name="chunks_v1",
            prefetch=[
                models.Prefetch(query=qvec, using="dense", limit=dense_limit, filter=flt),
                models.Prefetch(query=sparse_query, using="sparse", limit=dense_limit, filter=flt),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=top_k, with_payload=True,
        )
    except Exception:
        return None
    out = []
    for p in resp.points:
        payload = p.payload or {}
        out.append(RetrievedChunk(
            chunk_id=str(payload.get("chunk_id") or p.id), document_id=str(payload.get("document_id", "")),
            document_title="", text="", score=float(p.score),
            section_path=str(payload.get("section_path", "")), page_start=payload.get("page_start"),
        ))
    return out


def _detect_conflict(result: RetrievalResult, db) -> None:
    # Simple v1 heuristic: top-2 chunks from different documents with near-equal
    # top scores but divergent numeric tokens -> flagged for the engine to surface.
    if len(result.chunks) >= 2:
        a, b = result.chunks[0], result.chunks[1]
        if a.document_id != b.document_id and abs(a.score - b.score) < 0.02 and a.score > 0:
            result.conflict = bool({t for t in tokenize(a.text) if t.isdigit()}
                                   ^ {t for t in tokenize(b.text) if t.isdigit()})
