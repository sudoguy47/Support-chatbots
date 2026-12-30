"""Document extraction port (ADR-0002: Docling only for v1).

Lightweight extractors always available; Docling used for PDF/DOCX when the
optional extra is installed, with honest fallbacks (pypdf / docx XML) whose
use is recorded in the result provenance.
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

from bs4 import BeautifulSoup


@dataclass
class ExtractedDoc:
    text: str
    title: str = ""
    page_count: int = 0
    provenance: list[str] = field(default_factory=list)
    sections: list[dict] = field(default_factory=list)  # {heading, text, page}


def _sections_from_text(text: str) -> list[dict]:
    sections, current_heading, buf = [], "", []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#") and len(stripped) > 1:
            if buf:
                sections.append({"heading": current_heading, "text": "\n".join(buf).strip()})
            current_heading = stripped.lstrip("#").strip()
            buf = []
        else:
            buf.append(line)
    if buf:
        sections.append({"heading": current_heading, "text": "\n".join(buf).strip()})
    return [s for s in sections if s["text"]]


def _try_docling(data: bytes, suffix: str) -> ExtractedDoc | None:
    try:
        from docling.document_converter import DocumentConverter
    except Exception:
        return None
    try:
        import tempfile, os
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
            f.write(data)
            path = f.name
        try:
            result = DocumentConverter().convert(path)
            md = result.document.export_to_markdown()
        finally:
            os.unlink(path)
        return ExtractedDoc(text=md, provenance=["docling"], sections=_sections_from_text(md))
    except Exception:
        return None


def extract_bytes(data: bytes, filename: str, mime: str) -> ExtractedDoc:
    name = (filename or "").lower()
    suffix = "." + name.rsplit(".", 1)[-1] if "." in name else ""

    if suffix in {".pdf", ".docx"}:
        docling = _try_docling(data, suffix)
        if docling:
            return docling

    if suffix == ".pdf" or mime == "application/pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        pages = [(p.extract_text() or "") for p in reader.pages]
        text = "\n\n".join(pages)
        return ExtractedDoc(text=text, page_count=len(pages), provenance=["pypdf"],
                            sections=[{"heading": "", "text": text, "page": i + 1}
                                      for i, t in enumerate(pages) if t.strip()])

    if suffix == ".docx":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = z.read("word/document.xml")
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        root = ET.fromstring(xml)
        paras = ["".join(t.text or "" for t in p.findall(".//w:t", ns))
                 for p in root.findall(".//w:p", ns)]
        text = "\n".join(paras)
        return ExtractedDoc(text=text, provenance=["docx-xml-fallback"], sections=_sections_from_text(text))

    if suffix in {".html", ".htm"} or mime == "text/html":
        soup = BeautifulSoup(data, "html.parser")
        title = soup.title.get_text(strip=True) if soup.title else ""
        text = soup.get_text("\n")
        return ExtractedDoc(text=text, title=title, provenance=["bs4"], sections=_sections_from_text(text))

    if suffix == ".csv" or mime == "text/csv":
        text_data = data.decode("utf-8", errors="replace")
        reader = csv.reader(io.StringIO(text_data))
        rows = list(reader)
        text_lines = []
        if rows:
            header = rows[0]
            for r in rows[1:]:
                text_lines.append("; ".join(f"{h}: {v}" for h, v in zip(header, r)))
        text = "\n".join(text_lines)
        return ExtractedDoc(text=text, provenance=["csv"], sections=_sections_from_text(text))

    if suffix == ".json":
        obj = json.loads(data.decode("utf-8", errors="replace"))
        text = json.dumps(obj, ensure_ascii=False, indent=1)
        return ExtractedDoc(text=text, provenance=["json"], sections=_sections_from_text(text))

    # Default: plain text / markdown / unknown -> decode as text.
    text = data.decode("utf-8", errors="replace")
    return ExtractedDoc(text=text, provenance=["text"], sections=_sections_from_text(text))
