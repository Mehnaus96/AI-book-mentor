from __future__ import annotations

import hashlib
import logging
import math
import re
from typing import List, Optional, Tuple

import httpx
import numpy as np

from app.core.config import settings

logger = logging.getLogger(__name__)

LOCAL_DIM = 384
TOKEN_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_\-]{1,}")


def _hash_signed(token: str, dim: int = LOCAL_DIM) -> Tuple[int, float]:
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "little")
    idx = val % dim
    sign = 1.0 if (val & 1) == 0 else -1.0
    return idx, sign


def local_embed_texts(texts: List[str], dim: int = LOCAL_DIM) -> List[List[float]]:
    """Deterministic L2-normalized feature-hashed unigram+bigram+char-trigram embedding.

    Real vector geometry in 384 dimensions: works 100% locally offline with zero API keys,
    supports semantic-lexical cosine similarity across documents and queries.
    """
    vectors: List[List[float]] = []
    for text in texts:
        vec = np.zeros(dim, dtype=np.float32)
        tokens = [t.lower() for t in TOKEN_RE.findall(text or "")]
        if not tokens:
            vectors.append(vec.tolist())
            continue

        # Sublinear TF weighting for unigrams
        counts = {}
        for t in tokens:
            counts[t] = counts.get(t, 0) + 1
        for tok, cnt in counts.items():
            weight = 1.0 + math.log(cnt)
            idx, sign = _hash_signed(f"u:{tok}", dim)
            vec[idx] += sign * weight
            # Character 4-grams capture morphology (e.g. habit/habits/habitual)
            if len(tok) >= 5:
                for i in range(len(tok) - 3):
                    idx_c, sign_c = _hash_signed(f"c:{tok[i:i+4]}", dim)
                    vec[idx_c] += sign_c * (weight * 0.25)

        # Bigrams capture concepts (e.g. "deep work", "habit loop", "prompt injection")
        for a, b in zip(tokens, tokens[1:]):
            idx_b, sign_b = _hash_signed(f"b:{a}_{b}", dim)
            vec[idx_b] += sign_b * 0.8

        norm = float(np.linalg.norm(vec))
        if norm > 1e-8:
            vec /= norm
        vectors.append([round(float(x), 6) for x in vec])
    return vectors


def cosine_similarity(a: List[float], b: List[float]) -> float:
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    if va.shape != vb.shape or va.size == 0:
        return 0.0
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    if denom < 1e-8:
        return 0.0
    return float(np.dot(va, vb) / denom)


async def embed_texts(
    texts: List[str],
    provider: str = "local_hash",
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
) -> Tuple[List[List[float]], str]:
    """Embed texts using the configured provider. Returns (vectors, actual_model_name)."""
    if not texts:
        return [], "none"

    prov = (provider or "local_hash").lower()

    if prov == "openai" and api_key:
        eff_model = model or "text-embedding-3-small"
        endpoint = (base_url or "https://api.openai.com/v1").rstrip("/") + "/embeddings"
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        all_vecs: List[List[float]] = []
        batch_size = 64
        async with httpx.AsyncClient(timeout=45.0) as client:
            for i in range(0, len(texts), batch_size):
                batch = [t[:8000] for t in texts[i : i + batch_size]]
                resp = await client.post(
                    endpoint,
                    headers=headers,
                    json={"model": eff_model, "input": batch},
                )
                resp.raise_for_status()
                data = resp.json()
                items = sorted(data["data"], key=lambda x: x["index"])
                all_vecs.extend([item["embedding"] for item in items])
        return all_vecs, eff_model

    if prov == "ollama":
        eff_model = model or "nomic-embed-text"
        endpoint = (base_url or settings.OLLAMA_BASE_URL).rstrip("/") + "/api/embeddings"
        all_vecs = []
        async with httpx.AsyncClient(timeout=45.0) as client:
            for text in texts:
                resp = await client.post(
                    endpoint,
                    json={"model": eff_model, "prompt": text[:8000]},
                )
                resp.raise_for_status()
                all_vecs.append(resp.json()["embedding"])
        return all_vecs, eff_model

    # Default local deterministic vector embeddings
    return local_embed_texts(texts, dim=LOCAL_DIM), settings.DEFAULT_EMBEDDING_MODEL
