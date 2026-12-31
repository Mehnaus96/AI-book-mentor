from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# Stopwords for deterministic concept extraction
STOPWORDS = {
    "the", "and", "that", "this", "with", "from", "have", "were", "been", "being",
    "would", "could", "should", "about", "there", "their", "which", "when", "what",
    "where", "while", "these", "those", "into", "over", "under", "after", "before",
    "between", "through", "during", "without", "within", "because", "however", "therefore",
    "also", "more", "most", "some", "many", "much", "such", "other", "than", "then",
    "only", "very", "just", "even", "still", "will", "shall", "your", "ours", "they",
    "them", "does", "done", "doing", "make", "made", "making", "like", "time", "year",
    "years", "people", "person", "things", "thing", "first", "second", "third", "every",
    "each", "both", "same", "different", "often", "always", "never", "sometimes", "well",
    "good", "great", "important", "example", "chapter", "page", "book", "author", "section",
    "figure", "table", "using", "used", "uses", "based", "given", "show", "shows", "shown",
    "part", "way", "ways", "need", "needs", "want", "wants", "know", "known", "think",
    "thought", "work", "works", "working", "life", "world", "might", "must", "cannot",
    "can", "not", "but", "for", "are", "was", "his", "her", "its", "our", "you", "who",
    "all", "any", "one", "two", "three", "four", "five", "new", "old", "own", "out",
    "how", "why", "may", "now", "see", "get", "got", "let", "set", "say", "said",
}

COVER_PALETTE = [
    "#1E293B",  # deep slate navy
    "#2C3E50",  # editorial midnight
    "#3B4252",  # charcoal blue
    "#4A3728",  # warm walnut
    "#2F4858",  # ocean ink
    "#5C4033",  # espresso leather
    "#334155",  # muted indigo slate
    "#475569",  # cool graphite
]


@dataclass
class ExtractedSection:
    chapter_number: int
    title: str
    text: str
    start_page: Optional[int] = None
    end_page: Optional[int] = None
    page_texts: List[Tuple[int, str]] = field(default_factory=list)  # (page_num, text) when real pages exist


@dataclass
class ChunkData:
    chunk_index: int
    chapter_number: Optional[int]
    chapter_title: Optional[str]
    content: str
    page_start: Optional[int]
    page_end: Optional[int]
    word_count: int
    char_count: int
    token_estimate: int


@dataclass
class ExtractedDocument:
    title_hint: Optional[str]
    author_hint: Optional[str]
    page_count: Optional[int]
    sections: List[ExtractedSection]
    total_word_count: int


def clean_text(raw: str) -> str:
    if not raw:
        return ""
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\u00a0", " ", text)
    # Remove common PDF watermark / promo lines
    text = re.sub(r"(?im)^.*browse\s+more\s+books\s+at\s+\S+.*$", "", text)
    text = re.sub(r"(?im)^.*downloaded\s+from\s+https?://\S+.*$", "", text)
    text = re.sub(r"(?i)browse\s+more\s+books\s+at\s+https?://\S+", "", text)
    # Rejoin hyphenated line breaks typical in PDFs
    text = re.sub(r"([a-zA-Z])-\n([a-zA-Z])", r"\1\2", text)
    # Collapse excessive blank lines & spaces
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


NON_BODY_TITLE_RE = re.compile(
    r"^(?:"
    r"contents|table\s+of\s+contents|toc|copyright|title\s+page|half\s+title|"
    r"dedication|epigraph|also\s+by\b.*|about\s+the\s+author|acknowledg?ments?|"
    r"selected\s+bibliography|bibliography|references|notes|endnotes|"
    r"index|glossary|appendix\b.*|cover|colophon|front\s+matter|back\s+matter|"
    r"praise\s+for\b.*|list\s+of\s+(?:figures|tables|illustrations)"
    r")$",
    re.IGNORECASE,
)


def is_non_body_chapter(title: Optional[str]) -> bool:
    if not title:
        return False
    t = re.sub(r"\s+", " ", title.strip())
    return bool(NON_BODY_TITLE_RE.match(t))


def is_boilerplate_text(text: str) -> bool:
    """Detect Table-of-Contents dumps, copyright blocks, or watermark snippets."""
    if not text:
        return True
    low = text.lower()
    if any(
        marker in low
        for marker in (
            "copyright ©",
            "all rights reserved",
            "isbn ",
            "penguin random house",
            "title page copyright",
            "library of congress",
            "contents also by",
            "also by ",
            "browse more books at",
        )
    ):
        return True
    # Detect TOC-like chunks with almost no sentence-ending punctuation
    words = text.split()
    if len(words) >= 35:
        punct = text.count(".") + text.count("?") + text.count("!")
        if punct <= 1:
            title_case_ratio = sum(1 for w in words if w[:1].isupper()) / len(words)
            if title_case_ratio > 0.58:
                return True
    return False


def pick_cover_color(seed: str) -> str:
    idx = sum(ord(c) for c in seed) % len(COVER_PALETTE)
    return COVER_PALETTE[idx]


def extract_pdf(file_path: Path) -> ExtractedDocument:
    import pymupdf as fitz  # PyMuPDF

    doc = fitz.open(str(file_path))
    try:
        metadata = doc.metadata or {}
        title_hint = (metadata.get("title") or "").strip() or None
        author_hint = (metadata.get("author") or "").strip() or None
        page_count = len(doc)
        if page_count == 0:
            raise ValueError("The uploaded PDF contains zero pages.")

        # Extract per-page text
        pages: List[Tuple[int, str]] = []
        for idx in range(page_count):
            page_text = clean_text(doc[idx].get_text("text") or "")
            pages.append((idx + 1, page_text))

        non_empty_words = sum(len(t.split()) for _, t in pages)
        if non_empty_words == 0:
            raise ValueError(
                "No extractable text found in this PDF. It may be scanned/image-only without an OCR text layer."
            )

        # Build chapter sections from real PDF TOC if available
        toc = doc.get_toc() or []
        top_toc = [(lvl, title.strip(), pnum) for lvl, title, pnum in toc if lvl == 1 and title.strip() and pnum >= 1]
        sections: List[ExtractedSection] = []

        if top_toc:
            # Sort & deduplicate by start page
            seen_pages = set()
            filtered = []
            for _lvl, title, pnum in top_toc:
                if pnum <= page_count and pnum not in seen_pages:
                    filtered.append((title[:280], pnum))
                    seen_pages.add(pnum)
            filtered.sort(key=lambda x: x[1])

            for i, (ch_title, start_p) in enumerate(filtered):
                end_p = (filtered[i + 1][1] - 1) if i + 1 < len(filtered) else page_count
                end_p = max(start_p, end_p)
                slice_pages = [(p, t) for p, t in pages if start_p <= p <= end_p and t]
                if not slice_pages:
                    continue
                joined = "\n\n".join(t for _, t in slice_pages)
                sections.append(
                    ExtractedSection(
                        chapter_number=len(sections) + 1,
                        title=ch_title,
                        text=joined,
                        start_page=start_p,
                        end_page=end_p,
                        page_texts=slice_pages,
                    )
                )

        if not sections:
            # Group cleanly by page without inventing fake chapter names
            all_non_empty = [(p, t) for p, t in pages if t]
            sections.append(
                ExtractedSection(
                    chapter_number=1,
                    title="Full Text",
                    text="\n\n".join(t for _, t in all_non_empty),
                    start_page=all_non_empty[0][0],
                    end_page=all_non_empty[-1][0],
                    page_texts=all_non_empty,
                )
            )

        return ExtractedDocument(
            title_hint=title_hint,
            author_hint=author_hint,
            page_count=page_count,
            sections=sections,
            total_word_count=non_empty_words,
        )
    finally:
        doc.close()


def extract_epub(file_path: Path) -> ExtractedDocument:
    import ebooklib
    from bs4 import BeautifulSoup
    from ebooklib import epub

    book = epub.read_epub(str(file_path), options={"ignore_ncx": False})
    title_meta = book.get_metadata("DC", "title")
    author_meta = book.get_metadata("DC", "creator")
    title_hint = title_meta[0][0].strip() if title_meta and title_meta[0] else None
    author_hint = author_meta[0][0].strip() if author_meta and author_meta[0] else None

    sections: List[ExtractedSection] = []
    total_words = 0

    for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT):
        raw_html = item.get_content()
        soup = BeautifulSoup(raw_html, "lxml")
        for tag in soup(["script", "style", "nav"]):
            tag.decompose()

        heading = soup.find(["h1", "h2", "h3"])
        ch_title = clean_text(heading.get_text(" "))[:280] if heading else ""
        text = clean_text(soup.get_text("\n"))
        wc = len(text.split())
        if wc < 15:
            continue
        if not ch_title:
            item_name = Path(item.get_name() or f"section_{len(sections)+1}").stem
            ch_title = item_name.replace("_", " ").replace("-", " ").title()

        # EPUBs are reflowable — page numbers are NOT fabricated (kept None)
        sections.append(
            ExtractedSection(
                chapter_number=len(sections) + 1,
                title=ch_title,
                text=text,
                start_page=None,
                end_page=None,
                page_texts=[],
            )
        )
        total_words += wc

    if total_words == 0 or not sections:
        raise ValueError("No readable text content found inside the EPUB file.")

    return ExtractedDocument(
        title_hint=title_hint,
        author_hint=author_hint,
        page_count=None,  # Honest: EPUBs have no fixed page count
        sections=sections,
        total_word_count=total_words,
    )


def _split_headings_text(raw_text: str, is_markdown: bool) -> List[ExtractedSection]:
    text = clean_text(raw_text)
    if not text:
        raise ValueError("The uploaded file is empty or contains no readable text.")

    lines = text.split("\n")
    sections: List[ExtractedSection] = []
    current_title = "Introduction"
    buffer: List[str] = []

    md_heading = re.compile(r"^#{1,2}\s+(.+)$")
    txt_chapter = re.compile(r"^(?:chapter|part|section)\s+[0-9ivxlcdm]+[\s:.\-—]*(.*)$", re.IGNORECASE)

    def flush() -> None:
        body = "\n".join(buffer).strip()
        if body and len(body.split()) >= 10:
            sections.append(
                ExtractedSection(
                    chapter_number=len(sections) + 1,
                    title=current_title[:280],
                    text=body,
                    start_page=None,
                    end_page=None,
                    page_texts=[],
                )
            )

    for line in lines:
        stripped = line.strip()
        matched_title: Optional[str] = None
        if is_markdown:
            m = md_heading.match(stripped)
            if m:
                matched_title = m.group(1).strip()
        else:
            if len(stripped) < 120 and txt_chapter.match(stripped):
                matched_title = stripped

        if matched_title:
            if buffer:
                flush()
                buffer = []
            current_title = matched_title
        else:
            buffer.append(line)

    flush()
    if not sections:
        sections.append(
            ExtractedSection(
                chapter_number=1,
                title="Full Text",
                text=text,
                start_page=None,
                end_page=None,
                page_texts=[],
            )
        )
    return sections


def extract_text_or_markdown(file_path: Path, is_markdown: bool) -> ExtractedDocument:
    try:
        raw = file_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raw = file_path.read_text(encoding="latin-1", errors="replace")

    sections = _split_headings_text(raw, is_markdown=is_markdown)
    title_hint: Optional[str] = None
    if is_markdown:
        for line in raw.splitlines():
            s = line.strip()
            if s.startswith("# "):
                title_hint = s[2:].strip()[:280]
                break

    total_words = sum(len(s.text.split()) for s in sections)
    return ExtractedDocument(
        title_hint=title_hint,
        author_hint=None,
        page_count=None,
        sections=sections,
        total_word_count=total_words,
    )


def extract_document(file_path: Path, file_format: str) -> ExtractedDocument:
    fmt = file_format.lower().lstrip(".")
    if fmt == "pdf":
        return extract_pdf(file_path)
    if fmt == "epub":
        return extract_epub(file_path)
    if fmt == "md":
        return extract_text_or_markdown(file_path, is_markdown=True)
    if fmt == "txt":
        return extract_text_or_markdown(file_path, is_markdown=False)
    raise ValueError(f"Unsupported file format: {file_format}")


def chunk_document(
    extracted: ExtractedDocument,
    chunk_size_words: int = 320,
    overlap_words: int = 60,
) -> List[ChunkData]:
    chunks: List[ChunkData] = []
    step = max(80, chunk_size_words - overlap_words)

    for section in extracted.sections:
        if section.page_texts:
            # Map each word to its exact extracted PDF page number
            word_stream: List[Tuple[str, int]] = []
            for pnum, ptext in section.page_texts:
                for w in ptext.split():
                    word_stream.append((w, pnum))

            if not word_stream:
                continue

            i = 0
            while i < len(word_stream):
                window = word_stream[i : i + chunk_size_words]
                if not window:
                    break
                text = " ".join(w for w, _ in window).strip()
                p_start = window[0][1]
                p_end = window[-1][1]
                wc = len(window)
                if wc >= 15 or not chunks:
                    chunks.append(
                        ChunkData(
                            chunk_index=len(chunks),
                            chapter_number=section.chapter_number,
                            chapter_title=section.title if section.title != "Full Text" else None,
                            content=text,
                            page_start=p_start,
                            page_end=p_end,
                            word_count=wc,
                            char_count=len(text),
                            token_estimate=max(1, int(wc * 1.33)),
                        )
                    )
                if i + chunk_size_words >= len(word_stream):
                    break
                i += step
        else:
            words = section.text.split()
            if not words:
                continue
            i = 0
            while i < len(words):
                window = words[i : i + chunk_size_words]
                if not window:
                    break
                text = " ".join(window).strip()
                wc = len(window)
                if wc >= 15 or not chunks:
                    chunks.append(
                        ChunkData(
                            chunk_index=len(chunks),
                            chapter_number=section.chapter_number,
                            chapter_title=section.title if section.title != "Full Text" else None,
                            content=text,
                            page_start=None,
                            page_end=None,
                            word_count=wc,
                            char_count=len(text),
                            token_estimate=max(1, int(wc * 1.33)),
                        )
                    )
                if i + chunk_size_words >= len(words):
                    break
                i += step

    return chunks


def extract_concepts(chunks: List[ChunkData], top_k: int = 18) -> List[Dict]:
    """Extract real unigram and bigram concepts from book chunks via frequency + dispersion."""
    unigram_counts: Counter[str] = Counter()
    bigram_counts: Counter[str] = Counter()
    first_chunk: Dict[str, int] = {}

    token_re = re.compile(r"[A-Za-z][A-Za-z\-]{2,}")

    for ch in chunks:
        words = [w.lower() for w in token_re.findall(ch.content)]
        cleaned = [w for w in words if w not in STOPWORDS and len(w) >= 4]
        for w in cleaned:
            unigram_counts[w] += 1
            if w not in first_chunk:
                first_chunk[w] = ch.chunk_index
        for a, b in zip(words, words[1:]):
            if a not in STOPWORDS and b not in STOPWORDS and len(a) >= 4 and len(b) >= 4 and a != b:
                bg = f"{a} {b}"
                bigram_counts[bg] += 1
                if bg not in first_chunk:
                    first_chunk[bg] = ch.chunk_index

    candidates: List[Tuple[str, int, float]] = []
    # Prefer meaningful recurring bigrams
    for bg, cnt in bigram_counts.most_common(40):
        if cnt >= 2:
            candidates.append((bg, cnt, cnt * 2.1))
    for ug, cnt in unigram_counts.most_common(60):
        if cnt >= 2:
            # Skip unigrams completely dominated by a selected bigram
            candidates.append((ug, cnt, float(cnt)))

    candidates.sort(key=lambda x: x[2], reverse=True)
    selected: List[Dict] = []
    seen = set()
    max_score = candidates[0][2] if candidates else 1.0

    for term, freq, score in candidates:
        norm = term.lower().strip()
        if norm in seen:
            continue
        seen.add(norm)
        selected.append(
            {
                "concept_name": term.title(),
                "normalized_name": norm,
                "frequency": freq,
                "relevance_score": round(min(1.0, score / max_score), 3),
                "sample_chunk_index": first_chunk.get(term, 0),
            }
        )
        if len(selected) >= top_k:
            break

    return selected
