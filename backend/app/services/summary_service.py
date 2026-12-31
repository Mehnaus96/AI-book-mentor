from __future__ import annotations

import io
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy.orm import Session

from app.models.book import Book, BookChapter, DocumentChunk
from app.models.learning import Summary
from app.models.user import UserPreference
from app.services.document_processor import is_boilerplate_text, is_non_body_chapter
from app.services.llm_provider import (
    generate_chat_completion,
    resolve_llm_config,
    split_sentences,
)
from app.services.rag_service import format_location

SUMMARY_TYPE_LABELS = {
    "short": "Short Summary",
    "detailed": "Detailed Summary",
    "chapter": "Chapter Summary",
    "takeaways": "Key Takeaways",
    "arguments": "Important Arguments",
    "lessons": "Practical Lessons",
    "quotations": "Verified Quotations",
    "flashcards": "Study Flashcards",
}


def _filter_body_chunks(chunks: List[DocumentChunk], allow_front_matter: bool = False) -> List[DocumentChunk]:
    if allow_front_matter:
        return chunks
    cleaned = [
        c for c in chunks
        if not is_non_body_chapter(c.chapter_title) and not is_boilerplate_text(c.content)
    ]
    return cleaned if cleaned else chunks


def _select_representative_chunks(chunks: List[DocumentChunk], max_chunks: int = 18) -> List[DocumentChunk]:
    if len(chunks) <= max_chunks:
        return chunks
    step = len(chunks) / max_chunks
    return [chunks[int(i * step)] for i in range(max_chunks)]


def _score_and_pick_diverse(
    candidates: List[Tuple[str, str, Optional[int], str]],  # (sent, loc, chunk_id, chapter_key)
    scorer,
    limit: int,
    max_per_chapter: int = 2,
) -> List[Tuple[str, str, Optional[int], str]]:
    ranked = sorted(candidates, key=scorer, reverse=True)
    picked: List[Tuple[str, str, Optional[int], str]] = []
    seen = set()
    ch_counts: Dict[str, int] = {}

    for item in ranked:
        sent, _loc, _cid, ch_key = item
        norm = sent.lower()[:72]
        if norm in seen:
            continue
        if ch_counts.get(ch_key, 0) >= max_per_chapter:
            continue
        seen.add(norm)
        ch_counts[ch_key] = ch_counts.get(ch_key, 0) + 1
        picked.append(item)
        if len(picked) >= limit:
            break
    if len(picked) < min(3, limit):
        for item in ranked:
            norm = item[0].lower()[:72]
            if norm in seen:
                continue
            seen.add(norm)
            picked.append(item)
            if len(picked) >= limit:
                break
    return picked


def _extract_verbatim_quotations(chunks: List[DocumentChunk], limit: int = 8) -> List[Dict[str, Any]]:
    """Extract REAL verbatim high-signal complete sentences from substantive body chunks."""
    cands: List[Tuple[str, str, Optional[int], str]] = []
    for c in chunks:
        loc = format_location(c)
        ch_key = c.chapter_title or f"chunk_{c.chunk_index}"
        for s in split_sentences(c.content, clean_fragments=True):
            if 50 <= len(s) <= 240:
                cands.append((s, loc, c.id, ch_key))

    def q_score(item):
        s = item[0]
        low = s.lower()
        sig = 0.0
        if '"' in s or "“" in s:
            sig += 2.2
        sig += sum(
            1.0
            for k in ("always", "never", "key", "truth", "principle", "habit", "focus", "power", "nature", "emotion", "understand", "human", "because", "therefore", "reason", "secret")
            if k in low
        )
        # Prefer crisp quotable lengths
        sig += 1.2 if 70 <= len(s) <= 170 else 0.0
        return sig

    picked = _score_and_pick_diverse(cands, q_score, limit=limit, max_per_chapter=1)
    return [{"quote": s, "chunk_id": cid, "location": loc or "Source excerpt"} for s, loc, cid, _ck in picked]


def _build_extractive_flashcards(chunks: List[DocumentChunk], book_title: str, limit: int = 8) -> List[Dict[str, str]]:
    cands: List[Tuple[str, str, str, str]] = []
    for c in chunks:
        loc = format_location(c)
        ch_key = c.chapter_title or f"chunk_{c.chunk_index}"
        for s in split_sentences(c.content, clean_fragments=True):
            if not (45 <= len(s) <= 230):
                continue
            m = re.match(
                r"^([A-Za-z][A-Za-z\s\-]{3,42})\s+(is|are|means|refers to|describes|requires|creates|produces)\s+(.+)$",
                s,
            )
            if m:
                front = f"According to {book_title}, what {m.group(2)} {m.group(1).strip().lower()}?"
                cands.append((front, s, loc or "Source excerpt", ch_key))
            elif c.chapter_title:
                front = f"What key idea is highlighted in '{c.chapter_title}'?"
                cands.append((front, s, loc or "Source excerpt", ch_key))

    cards: List[Dict[str, str]] = []
    used_ch: Dict[str, int] = {}
    seen_back = set()
    for front, back, loc, ch_key in cands:
        if back.lower()[:65] in seen_back:
            continue
        if used_ch.get(ch_key, 0) >= 1 and len(cands) > limit * 2:
            continue
        seen_back.add(back.lower()[:65])
        used_ch[ch_key] = used_ch.get(ch_key, 0) + 1
        cards.append({"front": front, "back": back, "location": loc})
        if len(cards) >= limit:
            break
    return cards


async def generate_book_summary(
    db: Session,
    user_id: int,
    book: Book,
    summary_type: str,
    pref: Optional[UserPreference],
    chapter_id: Optional[int] = None,
) -> Summary:
    if summary_type not in SUMMARY_TYPE_LABELS:
        raise ValueError(f"Unsupported summary type: {summary_type}")

    chapter: Optional[BookChapter] = None
    query = db.query(DocumentChunk).filter(DocumentChunk.book_id == book.id, DocumentChunk.user_id == user_id)
    if chapter_id:
        chapter = db.query(BookChapter).filter(BookChapter.id == chapter_id, BookChapter.book_id == book.id).first()
        if not chapter:
            raise ValueError("Selected chapter was not found for this book.")
        query = query.filter(DocumentChunk.chapter_id == chapter.id)

    raw_chunks = query.order_by(DocumentChunk.chunk_index).all()
    if not raw_chunks:
        raise ValueError("No processed text chunks found for this book. Please ensure ingestion completed.")

    body_chunks = _filter_body_chunks(raw_chunks, allow_front_matter=bool(chapter_id))
    sampled = _select_representative_chunks(body_chunks, max_chunks=24)

    citations = [
        {
            "ref": i + 1,
            "chunk_id": c.id,
            "book_id": book.id,
            "book_title": book.title,
            "location": format_location(c),
            "excerpt": c.content[:260],
        }
        for i, c in enumerate(sampled[:6])
    ]
    title_suffix = f" — {chapter.title}" if chapter else ""
    summary_title = f"{SUMMARY_TYPE_LABELS[summary_type]}: {book.title}{title_suffix}"

    # Quotations are ALWAYS strictly verbatim from clean body chunks
    if summary_type == "quotations":
        quotes = _extract_verbatim_quotations(sampled, limit=10)
        lines = [
            f"## Verified Quotations from *{book.title}*{title_suffix}",
            "*Every quotation below is extracted verbatim from substantive body chapters with exact references.*",
        ]
        for i, q in enumerate(quotes, start=1):
            lines.append(f"{i}. > \"{q['quote']}\"\n   *— {book.author} ({q['location']})*")
        rec = Summary(
            user_id=user_id,
            book_id=book.id,
            chapter_id=chapter_id,
            summary_type=summary_type,
            title=summary_title,
            content_markdown="\n\n".join(lines),
            structured_data={"quotations": quotes},
            source_citations=citations,
            provider_used="verbatim_extractor",
            model_used="exact-body-matcher",
            is_extractive_mode=True,
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return rec

    cfg = resolve_llm_config(pref)
    structured_data: Dict[str, Any] = {}

    if cfg.provider == "extractive":
        # Collect clean sentence pool tagged with chapter
        sent_pool: List[Tuple[str, str, Optional[int], str]] = []
        for c in sampled:
            loc = format_location(c)
            ch_key = c.chapter_title or f"sec_{c.chunk_index}"
            for s in split_sentences(c.content, clean_fragments=True):
                sent_pool.append((s, loc, c.id, ch_key))

        if summary_type == "flashcards":
            cards = _build_extractive_flashcards(sampled, book.title, limit=8)
            structured_data = {"flashcards": cards}
            content_md = "\n\n".join(
                f"**Card {i+1}**\n- **Q:** {card['front']}\n- **A:** {card['back']}\n- *Ref:* {card['location']}"
                for i, card in enumerate(cards)
            )
        elif summary_type == "short":
            def sc_short(item):
                s = item[0]
                low = s.lower()
                thesis = sum(1.3 for k in ("human nature", "goal", "purpose", "understand", "law", "principle", "book", "learn", "master", "power", "emotional", "behavior") if k in low)
                return thesis + (1.0 if 60 <= len(s) <= 200 else 0.0)

            picked = _score_and_pick_diverse(sent_pool, sc_short, limit=5, max_per_chapter=1)
            content_md = (
                f"### Short Summary: {book.title}{title_suffix}\n\n"
                + " ".join(s for s, _, _, _ in picked)
                + "\n\n*Synthesized from key substantive chapters (front matter, copyright, and TOC excluded). Local Extractive Mode.*"
            )
        elif summary_type == "detailed" and not chapter_id:
            # Real chapter-by-chapter digest across major substantive chapters!
            by_ch: Dict[str, List[Tuple[str, str]]] = {}
            ch_order: List[str] = []
            for s, loc, _cid, ch_key in sent_pool:
                if ch_key not in by_ch:
                    by_ch[ch_key] = []
                    ch_order.append(ch_key)
                if len(by_ch[ch_key]) < 2:
                    by_ch[ch_key].append((s, loc))
            lines = [f"### Detailed Chapter-by-Chapter Digest: {book.title}", ""]
            for ch_name in ch_order[:12]:
                lines.append(f"**{ch_name}**")
                for s, loc in by_ch[ch_name]:
                    lines.append(f"- {s}" + (f" `({loc})`" if loc else ""))
                lines.append("")
            content_md = "\n".join(lines)
        elif summary_type == "detailed":
            picked = _score_and_pick_diverse(sent_pool, lambda it: 1.0 if 75 <= len(it[0]) <= 240 else 0.2, limit=10, max_per_chapter=10)
            content_md = (
                f"### Detailed Summary: {book.title}{title_suffix}\n\n"
                + "\n\n".join(f"- {s}" + (f" `({loc})`" if loc else "") for s, loc, _, _ in picked)
            )
        elif summary_type == "takeaways":
            def sc_take(item):
                s = item[0]
                low = s.lower()
                return sum(1.1 for k in ("key", "understand", "always", "never", "remember", "power", "realize", "tend to", "hidden", "truth", "drives") if k in low) + (0.8 if 55 <= len(s) <= 210 else 0.0)

            picked = _score_and_pick_diverse(sent_pool, sc_take, limit=8, max_per_chapter=1)
            structured_data = {"items": [s for s, _, _, _ in picked]}
            content_md = (
                f"### Key Takeaways: {book.title}{title_suffix}\n\n"
                + "\n".join(f"{i+1}. {s}" + (f" `({loc})`" if loc else "") for i, (s, loc, _, _) in enumerate(picked))
            )
        elif summary_type == "arguments":
            def sc_arg(item):
                low = item[0].lower()
                return sum(1.5 for k in ("because", "therefore", "reason", "evidence", "argue", "leads to", "causes", "root of", "result of", "proves", "shows that", "driven by", "compelled") if k in low)

            picked = _score_and_pick_diverse(sent_pool, sc_arg, limit=7, max_per_chapter=1)
            content_md = (
                f"### Important Arguments: {book.title}{title_suffix}\n\n"
                + "\n".join(f"- {s}" + (f" `({loc})`" if loc else "") for s, loc, _, _ in picked)
            )
        elif summary_type == "lessons":
            def sc_les(item):
                low = item[0].lower()
                return sum(1.5 for k in ("must ", "should ", "learn to", "observe", "practice", "cultivate", "avoid", "beware", "recognize", "reflect", "pause", "train", "transform", "turn ", "step back", "focus on") if k in low)

            picked = _score_and_pick_diverse(sent_pool, sc_les, limit=7, max_per_chapter=1)
            content_md = (
                f"### Practical Lessons: {book.title}{title_suffix}\n\n"
                + "\n".join(f"- {s}" + (f" `({loc})`" if loc else "") for s, loc, _, _ in picked)
            )
        else:  # chapter
            # Pick evenly spread clean sentences across the whole chapter
            step = max(1, len(sent_pool) // 8)
            picked = sent_pool[::step][:8]
            content_md = (
                f"### Chapter Summary: {chapter.title if chapter else book.title}\n\n"
                + "\n\n".join(f"- {s}" + (f" `({loc})`" if loc else "") for s, loc, _, _ in picked)
            )

        rec = Summary(
            user_id=user_id,
            book_id=book.id,
            chapter_id=chapter_id,
            summary_type=summary_type,
            title=summary_title,
            content_markdown=content_md,
            structured_data=structured_data,
            source_citations=citations,
            provider_used="extractive",
            model_used="diverse-body-extractive-v2",
            is_extractive_mode=True,
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return rec

    # Generative LLM mode
    context = "\n\n---\n\n".join(
        f"[{i+1}] ({format_location(c) or 'Excerpt'}): {c.content}" for i, c in enumerate(sampled[:14])
    )
    prompts = {
        "short": "Write a crisp 1-2 paragraph executive summary grounded strictly in the excerpts.",
        "detailed": "Write a structured, detailed summary with headings covering the core thesis, progression, and conclusions.",
        "chapter": "Summarize this chapter clearly: central claim, supporting points, and key transitions.",
        "takeaways": "List 6-8 sharp, memorable key takeaways in bullet form.",
        "arguments": "Outline the author's main arguments and supporting reasoning with inline [ref] citations.",
        "lessons": "Extract 6-8 actionable practical lessons a reader can apply immediately.",
        "flashcards": "Generate 8 study flashcards as JSON ONLY: {\"flashcards\": [{\"front\": \"...\", \"back\": \"...\", \"location\": \"...\"}]}. Base strictly on the excerpts.",
    }
    res = await generate_chat_completion(
        [
            {"role": "system", "content": "You are BookMentor AI's scholarly summarization engine. Never invent quotes, facts, or page numbers."},
            {"role": "user", "content": f"Book: {book.title} by {book.author}\n\n<excerpts>\n{context}\n</excerpts>\n\nTask: {prompts[summary_type]}"},
        ],
        cfg=cfg,
        temperature=0.2,
        max_tokens=1200,
    )
    content_md = res.content
    if summary_type == "flashcards":
        try:
            m = re.search(r"\{.*\}", res.content, re.DOTALL)
            parsed = json.loads(m.group(0)) if m else {}
            cards = parsed.get("flashcards", [])
            structured_data = {"flashcards": cards}
            content_md = "\n\n".join(
                f"**Card {i+1}**\n- **Q:** {c.get('front','')}\n- **A:** {c.get('back','')}"
                for i, c in enumerate(cards)
            ) or res.content
        except Exception:
            structured_data = {}

    rec = Summary(
        user_id=user_id,
        book_id=book.id,
        chapter_id=chapter_id,
        summary_type=summary_type,
        title=summary_title,
        content_markdown=content_md,
        structured_data=structured_data,
        source_citations=citations,
        provider_used=res.provider_used,
        model_used=res.model_used,
        is_extractive_mode=False,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def render_summary_pdf_bytes(summary: Summary) -> bytes:
    """Render a summary cleanly to a real downloadable PDF using ReportLab."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.8 * inch,
        leftMargin=0.8 * inch,
        topMargin=0.8 * inch,
        bottomMargin=0.8 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "BMTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=18, spaceAfter=12
    )
    meta_style = ParagraphStyle(
        "BMMeta", parent=styles["Normal"], fontName="Helvetica-Oblique", fontSize=9, spaceAfter=16
    )
    body_style = ParagraphStyle(
        "BMBody", parent=styles["Normal"], fontName="Helvetica", fontSize=10.5, leading=15, spaceAfter=8
    )

    def esc(text: str) -> str:
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    story = [
        Paragraph(esc(summary.title), title_style),
        Paragraph(
            esc(f"BookMentor AI  |  Type: {summary.summary_type}  |  Source engine: {summary.provider_used} ({summary.model_used})"),
            meta_style,
        ),
        Spacer(1, 8),
    ]

    for raw_line in summary.content_markdown.splitlines():
        line = raw_line.strip()
        if not line:
            story.append(Spacer(1, 6))
            continue
        cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", line)
        cleaned = re.sub(r"\*(.+?)\*", r"\1", cleaned)
        cleaned = cleaned.lstrip("#").strip()
        story.append(Paragraph(esc(cleaned), body_style))

    doc.build(story)
    return buffer.getvalue()
