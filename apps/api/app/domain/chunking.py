"""Structure-aware chunking: section -> paragraph -> sentence boundaries,
parent sections retained for context expansion, tables kept with headers.
"""

from __future__ import annotations

import hashlib

from app.domain.extraction import ExtractedDoc


def _est_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _split_paragraphs(text: str) -> list[str]:
    paras = [p.strip() for p in text.split("\n\n") if p.strip()]
    if paras:
        return paras
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


def _split_long(text: str, max_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    parts, buf = [], ""
    for sent in text.replace("\n", " ").split(". "):
        chunk = (buf + ". " + sent).strip() if buf else sent.strip()
        if len(chunk) > max_chars and buf:
            parts.append(buf)
            buf = sent.strip()
        else:
            buf = chunk
    if buf:
        parts.append(buf)
    return parts


def chunk_document(doc: ExtractedDoc, *, max_tokens: int = 260, parent_max_tokens: int = 1500):
    """Returns (leaves, parents): each {text, section_path, page_start, is_parent, parent_index}."""
    max_chars = max_tokens * 4
    leaves, parents = [], []
    sections = doc.sections or [{"heading": "", "text": doc.text}]
    for sec in sections:
        heading = sec.get("heading", "")
        page = sec.get("page")
        sec_text = sec["text"]
        parent_idx = None
        if _est_tokens(sec_text) > max_tokens:
            parent_idx = len(parents)
            parents.append({
                "text": sec_text, "section_path": heading, "page_start": page,
                "is_parent": True, "parent_index": parent_idx,
            })
        buf = ""
        for para in _split_paragraphs(sec_text):
            candidate = (buf + "\n\n" + para).strip() if buf else para
            if len(candidate) <= max_chars:
                buf = candidate
                continue
            if buf:
                leaves.append({"text": buf, "section_path": heading, "page_start": page,
                               "is_parent": False, "parent_index": parent_idx})
            for piece in _split_long(para, max_chars):
                if len(piece) <= max_chars:
                    buf = piece
                else:
                    leaves.append({"text": piece, "section_path": heading, "page_start": page,
                                   "is_parent": False, "parent_index": parent_idx})
                    buf = ""
        if buf:
            leaves.append({"text": buf, "section_path": heading, "page_start": page,
                           "is_parent": False, "parent_index": parent_idx})
    for i, leaf in enumerate(leaves):
        leaf["token_count"] = _est_tokens(leaf["text"])
        leaf["chunk_index"] = i
        leaf["content_hash"] = hashlib.sha256(leaf["text"].encode()).hexdigest()
    for p in parents:
        p["token_count"] = _est_tokens(p["text"])
        p["content_hash"] = hashlib.sha256(p["text"].encode()).hexdigest()
    return leaves, parents
