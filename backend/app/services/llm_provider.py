from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import AsyncGenerator, Dict, List, Optional, Tuple

import httpx

from app.core.config import settings
from app.core.security import decrypt_secret
from app.models.user import UserPreference

logger = logging.getLogger(__name__)


class LLMProviderError(Exception):
    """Structured error raised whenever an LLM provider call cannot be fulfilled."""

    def __init__(self, code: str, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass
class LLMConfig:
    provider: str  # openai | ollama | extractive
    model: str
    base_url: str
    api_key: str
    allow_external_llm: bool


@dataclass
class LLMResult:
    content: str
    provider_used: str
    model_used: str
    is_extractive_mode: bool


def resolve_llm_config(pref: Optional[UserPreference]) -> LLMConfig:
    if pref is None:
        return LLMConfig(
            provider=settings.DEFAULT_LLM_PROVIDER,
            model=settings.DEFAULT_LLM_MODEL,
            base_url=settings.DEFAULT_LLM_BASE_URL,
            api_key=settings.OPENAI_API_KEY,
            allow_external_llm=False,
        )
    api_key = decrypt_secret(pref.llm_api_key_encrypted) or (
        settings.OPENAI_API_KEY if pref.llm_provider == "openai" else ""
    )
    base_url = (pref.llm_base_url or "").strip()
    if not base_url and pref.llm_provider == "ollama":
        base_url = settings.OLLAMA_BASE_URL
    if not base_url and pref.llm_provider == "openai":
        base_url = "https://api.openai.com/v1"
    return LLMConfig(
        provider=(pref.llm_provider or "extractive").lower(),
        model=(pref.llm_model or settings.DEFAULT_LLM_MODEL).strip(),
        base_url=base_url,
        api_key=api_key,
        allow_external_llm=bool(pref.allow_external_llm),
    )


def _is_external_url(url: str) -> bool:
    u = (url or "").lower()
    if not u:
        return True
    return not any(h in u for h in ("localhost", "127.0.0.1", "0.0.0.0", "host.docker.internal"))


def validate_llm_consent_and_credentials(cfg: LLMConfig) -> None:
    if cfg.provider == "extractive":
        return
    if cfg.provider == "openai":
        if _is_external_url(cfg.base_url) and not cfg.allow_external_llm:
            raise LLMProviderError(
                code="external_consent_required",
                message=(
                    "External LLM consent is disabled. Enable 'Allow sending book excerpts to external AI providers' "
                    "in Settings, or switch to Local Ollama / Local Extractive Mode."
                ),
                status_code=403,
            )
        if not cfg.api_key and _is_external_url(cfg.base_url):
            raise LLMProviderError(
                code="missing_api_key",
                message=(
                    "No API key is configured for the OpenAI-compatible provider. "
                    "Add your API key in Settings or switch to Local Ollama / Local Extractive Mode."
                ),
                status_code=400,
            )
    elif cfg.provider == "ollama":
        if not cfg.base_url:
            raise LLMProviderError(
                code="missing_base_url",
                message="Ollama base URL is not configured.",
                status_code=400,
            )
    else:
        raise LLMProviderError(
            code="unsupported_provider",
            message=f"Unsupported LLM provider: {cfg.provider}",
            status_code=400,
        )


CONTENT_STOPWORDS = {
    "the", "and", "that", "this", "with", "from", "have", "were", "been", "being",
    "would", "could", "should", "about", "there", "their", "which", "when", "what",
    "where", "while", "these", "those", "into", "over", "under", "after", "before",
    "between", "through", "during", "without", "within", "because", "however", "therefore",
    "also", "more", "most", "some", "many", "much", "such", "other", "than", "then",
    "only", "very", "just", "even", "still", "will", "shall", "your", "ours", "they",
    "them", "does", "done", "doing", "make", "made", "making", "like", "time", "year",
    "years", "core", "main", "argument", "book", "books", "chapter", "section", "page",
    "author", "explain", "explains", "tell", "give", "show", "shows", "mean", "means",
    "work", "works", "good", "great", "important", "how", "why", "who", "are", "was",
    "for", "not", "but", "can", "may", "our", "you", "his", "her", "its", "one", "two",
    "three", "four", "five", "way", "ways", "thing", "things", "people", "person",
    "need", "needs", "want", "wants", "know", "known", "think", "thought", "life",
    "world", "might", "must", "into", "upon", "from", "that", "with", "have", "here",
    "step", "part", "read", "summary", "summarize", "lesson", "lessons", "example",
    "concept", "topic", "idea", "ideas", "point", "points", "law", "master",
}


def content_terms(text: str) -> List[str]:
    """Return meaningful lowercase content words (stopwords & question words stripped)."""
    toks = re.findall(r"[a-zA-Z]{3,}", (text or "").lower())
    return [t for t in toks if t not in CONTENT_STOPWORDS]


def split_sentences(text: str, clean_fragments: bool = True) -> List[str]:
    """Split text into complete, readable sentences, dropping mid-chunk fragments and boilerplate."""
    clean = re.sub(r"(?i)browse\s+more\s+books\s+at\s+https?://\S+", "", text or "")
    clean = re.sub(r"\s+", " ", clean).strip()
    if not clean:
        return []
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'“‘(\[])", clean)
    out: List[str] = []
    for p in parts:
        s = p.strip(" \t\r\n-–—•*")
        if len(s) < 35 or len(s) > 420:
            continue
        if clean_fragments:
            # Drop fragments cut off at the start of a chunk (must start with capital/quote)
            if not re.match(r"^[A-Z\"'“‘]", s):
                continue
            # Drop trailing incomplete sentences without ending punctuation
            if s[-1] not in ".!?\"'”’":
                continue
            low = s.lower()
            if any(bad in low for bad in ("copyright ©", "all rights reserved", "isbn ", "http://", "https://", "also by ", "title page")):
                continue
            words = s.split()
            if len(words) < 7:
                continue
            # Reject TOC-like runs of title-cased headers
            if sum(1 for w in words if w[:1].isupper()) / len(words) > 0.65:
                continue
        out.append(s)
    return out


def extractive_synthesize(
    query: str,
    passages: List[Dict],
    max_sentences: int = 6,
) -> str:
    """Honest, deterministic grounded synthesizer over real retrieved book passages.

    Ranks sentences by meaningful non-stopword query overlap + diversity across passages.
    NEVER invents facts or citations, and NEVER emits irrelevant filler when overlap is absent.
    """
    if not passages:
        return (
            "I could not find relevant passages in the selected books to answer this question. "
            "Try rephrasing your question with terms used in the book, or selecting additional books."
        )

    q_terms = set(content_terms(query))
    scored_sentences: List[Tuple[float, int, str, Dict]] = []

    for idx, p in enumerate(passages, start=1):
        sents = split_sentences(p.get("content", ""), clean_fragments=True)
        base_score = float(p.get("score", 0.0))
        for s in sents:
            s_terms = set(content_terms(s))
            exact_hits = len(q_terms & s_terms)
            # Light stem-prefix matching (e.g. habit/habits, emotion/emotional)
            prefix_hits = 0
            for qt in q_terms - s_terms:
                if len(qt) >= 5 and any(st.startswith(qt[:5]) or qt.startswith(st[:5]) for st in s_terms if len(st) >= 5):
                    prefix_hits += 1
            total_hits = exact_hits + prefix_hits * 0.75
            if q_terms and total_hits == 0:
                continue
            # Slight bonus for informative length (70-240 chars)
            len_bonus = 0.4 if 70 <= len(s) <= 240 else 0.0
            score = total_hits * 2.5 + base_score * 1.4 + len_bonus
            scored_sentences.append(
                (
                    score,
                    idx,
                    s,
                    {
                        "ref": idx,
                        "book_title": p.get("book_title", "Book"),
                        "location": p.get("location", ""),
                    },
                )
            )

    if not scored_sentences:
        terms_display = ", ".join(f"`{t}`" for t in sorted(q_terms)[:5]) or "your question"
        return (
            f"I searched your selected books, but none of the retrieved passages directly matched {terms_display}.\n\n"
            "Try asking about a chapter or concept from this book (check **My Library → Book Detail** for extracted chapters and concepts), "
            "or connect a generative LLM (**Ollama** or **OpenAI-Compatible**) in **Settings** for broader semantic synthesis."
        )

    scored_sentences.sort(key=lambda x: x[0], reverse=True)
    picked: List[Tuple[str, Dict]] = []
    seen = set()
    per_ref_count: Dict[int, int] = {}

    for _sc, ref_idx, s, meta in scored_sentences:
        norm = s.lower()[:75]
        if norm in seen:
            continue
        # Encourage diversity across retrieved passages (max 2 sentences per passage)
        if per_ref_count.get(ref_idx, 0) >= 2:
            continue
        seen.add(norm)
        per_ref_count[ref_idx] = per_ref_count.get(ref_idx, 0) + 1
        picked.append((s, meta))
        if len(picked) >= max_sentences:
            break

    lines = [
        "**Direct excerpts from your selected books** *(Local Extractive Mode — no generative LLM connected)*:",
        "",
    ]
    for s, meta in picked:
        loc_suffix = f", {meta['location']}" if meta["location"] else ""
        lines.append(f"- {s} `[{meta['ref']}: {meta['book_title']}{loc_suffix}]`")

    lines.append("")
    lines.append(
        "*Using Local Extractive Mode (quotes real matching sentences verbatim). For paraphrased explanations and deep conversation, connect **Ollama** or **OpenAI** in **Settings**.*"
    )
    return "\n".join(lines)


async def generate_chat_completion(
    messages: List[Dict[str, str]],
    cfg: LLMConfig,
    temperature: float = 0.2,
    max_tokens: int = 900,
) -> LLMResult:
    validate_llm_consent_and_credentials(cfg)

    if cfg.provider == "extractive":
        raise LLMProviderError(
            code="extractive_mode_only",
            message="Generative LLM is not active (Local Extractive Mode is selected).",
            status_code=400,
        )

    if cfg.provider == "openai":
        endpoint = cfg.base_url.rstrip("/") + "/chat/completions"
        headers = {"Content-Type": "application/json"}
        if cfg.api_key:
            headers["Authorization"] = f"Bearer {cfg.api_key}"
        payload = {
            "model": cfg.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(endpoint, headers=headers, json=payload)
                if resp.status_code == 401:
                    raise LLMProviderError("invalid_api_key", "API key rejected by LLM provider (401 Unauthorized).", 401)
                if resp.status_code == 429:
                    raise LLMProviderError("rate_limited", "LLM provider rate limit reached (429).", 429)
                resp.raise_for_status()
                data = resp.json()
                text = data["choices"][0]["message"]["content"]
                return LLMResult(content=text, provider_used="openai", model_used=cfg.model, is_extractive_mode=False)
        except LLMProviderError:
            raise
        except httpx.TimeoutException:
            raise LLMProviderError("llm_timeout", "Timed out waiting for response from the LLM provider.", 504)
        except httpx.HTTPError as exc:
            logger.error("OpenAI-compatible request failed: %s", exc)
            raise LLMProviderError("llm_connection_error", f"Could not reach LLM provider: {exc}", 502)

    if cfg.provider == "ollama":
        endpoint = cfg.base_url.rstrip("/") + "/api/chat"
        payload = {
            "model": cfg.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        try:
            async with httpx.AsyncClient(timeout=90.0) as client:
                resp = await client.post(endpoint, json=payload)
                resp.raise_for_status()
                data = resp.json()
                text = data.get("message", {}).get("content", "")
                if not text:
                    raise LLMProviderError("empty_response", "Ollama returned an empty response.", 502)
                return LLMResult(content=text, provider_used="ollama", model_used=cfg.model, is_extractive_mode=False)
        except LLMProviderError:
            raise
        except httpx.HTTPError as exc:
            logger.error("Ollama request failed: %s", exc)
            raise LLMProviderError(
                "ollama_unreachable",
                f"Could not connect to local Ollama at {cfg.base_url}. Ensure Ollama is running and model '{cfg.model}' is pulled.",
                502,
            )

    raise LLMProviderError("unsupported_provider", f"Unsupported provider: {cfg.provider}", 400)


async def stream_chat_completion(
    messages: List[Dict[str, str]],
    cfg: LLMConfig,
    temperature: float = 0.2,
    max_tokens: int = 900,
) -> AsyncGenerator[str, None]:
    """Yield incremental tokens for OpenAI-compatible or Ollama streaming APIs."""
    import json

    validate_llm_consent_and_credentials(cfg)

    if cfg.provider == "openai":
        endpoint = cfg.base_url.rstrip("/") + "/chat/completions"
        headers = {"Content-Type": "application/json"}
        if cfg.api_key:
            headers["Authorization"] = f"Bearer {cfg.api_key}"
        payload = {
            "model": cfg.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        async with httpx.AsyncClient(timeout=90.0) as client:
            async with client.stream("POST", endpoint, headers=headers, json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                        delta = chunk["choices"][0].get("delta", {}).get("content", "")
                        if delta:
                            yield delta
                    except Exception:
                        continue
        return

    if cfg.provider == "ollama":
        endpoint = cfg.base_url.rstrip("/") + "/api/chat"
        payload = {
            "model": cfg.model,
            "messages": messages,
            "stream": True,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }
        async with httpx.AsyncClient(timeout=90.0) as client:
            async with client.stream("POST", endpoint, json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                        delta = chunk.get("message", {}).get("content", "")
                        if delta:
                            yield delta
                        if chunk.get("done"):
                            break
                    except Exception:
                        continue
        return

    raise LLMProviderError("unsupported_provider", f"Streaming unsupported for provider: {cfg.provider}", 400)


async def test_llm_connection(cfg: LLMConfig) -> Dict:
    if cfg.provider == "extractive":
        return {
            "ok": True,
            "provider": "extractive",
            "model": "deterministic-grounded-extractive",
            "message": "Local Extractive Mode is active and ready. It synthesizes grounded excerpts directly from retrieved book passages with zero external data transfer.",
        }
    validate_llm_consent_and_credentials(cfg)
    result = await generate_chat_completion(
        messages=[
            {"role": "system", "content": "Reply with exactly: BookMentor connection verified."},
            {"role": "user", "content": "Ping"},
        ],
        cfg=cfg,
        temperature=0.0,
        max_tokens=32,
    )
    return {
        "ok": True,
        "provider": result.provider_used,
        "model": result.model_used,
        "message": f"Connected successfully. Response: {result.content.strip()[:120]}",
    }
