"""Embedding providers (ADR-0004).

- `hash` (dev default): deterministic offline token-hashing embeddings. Works
  with zero keys/network; lexical-overlap semantics only. Clearly a dev stand-in.
- `fastembed`: local semantic models (multilingual default).
- `hosted`: OpenAI-compatible embeddings API.
"""

from __future__ import annotations

import hashlib
import math
import re

from app.core.config import get_settings

TOKEN_RE = re.compile(r"[a-z0-9à-ÿ\u0980-\u09ff]+")


_SYNONYMS = {"response": "respond", "responds": "respond", "responded": "respond",
              "reply": "respond", "replies": "respond", "hours": "hour"}


def _stem(tok: str) -> str:
    # Conservative English suffix stemming for lexical matching (complaints->complaint,
    # invoices->invoice). Strip a single trailing 's' (not 'ss') before other rules.
    if tok in _SYNONYMS:
        return _SYNONYMS[tok]
    if len(tok) > 4 and tok.endswith("ies"):
        return tok[:-3] + "y"
    if len(tok) > 4 and tok.endswith("ing"):
        return tok[:-3]
    if len(tok) > 4 and tok.endswith("ed"):
        return tok[:-2]
    if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def tokenize(text: str) -> list[str]:
    return [_stem(t) for t in TOKEN_RE.findall(text.lower())]


class HashEmbeddingProvider:
    name = "hash"

    def __init__(self, dim: int):
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self.dim
            for tok in tokenize(text):
                h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
                idx = h % self.dim
                sign = 1.0 if (h >> 8) % 2 == 0 else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out


class FastEmbedProvider:
    name = "fastembed"

    def __init__(self, model: str):
        from fastembed import TextEmbedding  # optional extra (ADR-0004)

        self._model = TextEmbedding(model_name=model)
        self.dim = len(next(iter(self._model.embed(["test"]))))

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(x) for x in v] for v in self._model.embed(texts)]


class HostedEmbeddingProvider:
    name = "hosted"

    def __init__(self, model: str, dim: int):
        self.model = model
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        # Lazy import; exercised only when EMBEDDING_PROVIDER=hosted + API key set.
        import httpx

        s = get_settings()
        resp = httpx.post(
            "https://api.openai.com/v1/embeddings",
            headers={"Authorization": f"Bearer {s.llm_api_key}"},
            json={"model": self.model, "input": texts},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()["data"]
        return [d["embedding"] for d in sorted(data, key=lambda d: d["index"])]


_cache: dict[str, object] = {}


def get_embedding_provider():
    s = get_settings()
    key = f"{s.embedding_provider}:{s.embedding_dim}:{s.embedding_model}"
    if key not in _cache:
        if s.embedding_provider == "fastembed":
            _cache[key] = FastEmbedProvider(s.embedding_model)
        elif s.embedding_provider == "hosted":
            _cache[key] = HostedEmbeddingProvider(s.embedding_model, s.embedding_dim)
        else:
            _cache[key] = HashEmbeddingProvider(s.embedding_dim)
    return _cache[key]


def embedding_profile_id() -> str:
    s = get_settings()
    return f"{s.embedding_provider}-{s.embedding_dim}"
