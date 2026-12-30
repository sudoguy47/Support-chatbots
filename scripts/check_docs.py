"""Documentation validation for CI.

Checks every Markdown file (excluding vendored/generated trees):
- relative file links resolve to existing files (anchors stripped)
- ```mermaid fences are balanced
Exits non-zero on any failure. Run: python scripts/check_docs.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {"node_modules", ".venv", ".next", ".git", "__pycache__"}
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")


def iter_markdown() -> list[Path]:
    out = []
    for path in ROOT.rglob("*.md"):
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        out.append(path)
    return sorted(out)


def main() -> int:
    errors: list[str] = []
    files = iter_markdown()
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        if text.count("```") % 2 != 0:
            errors.append(f"{path.relative_to(ROOT)}: unbalanced code fences")
        for target in LINK_RE.findall(text):
            target = target.strip().strip("<>")
            if not target or target.startswith(("#", "http://", "https://", "mailto:")):
                continue
            file_part = target.split("#", 1)[0].split("?", 1)[0]
            if not file_part:
                continue
            resolved = (path.parent / file_part).resolve()
            if not resolved.exists():
                errors.append(f"{path.relative_to(ROOT)}: broken link -> {target}")
    if errors:
        print("DOC CHECK FAILED:")
        for e in errors:
            print(" -", e)
        return 1
    print(f"docs ok: {len(files)} markdown files, all relative links resolve, fences balanced")
    return 0


if __name__ == "__main__":
    sys.exit(main())
