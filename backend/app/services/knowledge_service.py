from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.book import Book, DocumentChunk
from app.models.learning import BookConcept
from app.models.user import UserPreference
from app.services.llm_provider import generate_chat_completion, resolve_llm_config, split_sentences
from app.services.rag_service import build_citations_payload, retrieve_passages


def build_knowledge_graph(
    db: Session,
    user_id: int,
    search_query: Optional[str] = None,
) -> Dict[str, Any]:
    books = (
        db.query(Book)
        .filter(Book.user_id == user_id, Book.is_security_sandbox == False, Book.processing_status == "completed")  # noqa: E712
        .all()
    )
    if not books:
        return {"nodes": [], "edges": [], "shared_concepts": [], "categories": []}

    book_map = {b.id: b for b in books}
    concepts = (
        db.query(BookConcept)
        .filter(BookConcept.user_id == user_id, BookConcept.book_id.in_(list(book_map.keys())))
        .order_by(BookConcept.relevance_score.desc())
        .all()
    )

    q = (search_query or "").strip().lower()
    nodes: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []
    concept_to_books: Dict[str, List[int]] = defaultdict(list)
    categories_seen = set()

    for b in books:
        nodes.append(
            {
                "id": f"book:{b.id}",
                "type": "book",
                "label": b.title,
                "subtitle": b.author,
                "category": b.category,
                "book_id": b.id,
                "color": b.cover_color,
                "weight": max(1, b.chapter_count),
            }
        )
        cat_id = f"cat:{b.category.lower()}"
        if cat_id not in categories_seen:
            categories_seen.add(cat_id)
            nodes.append(
                {
                    "id": cat_id,
                    "type": "category",
                    "label": b.category,
                    "subtitle": "Category",
                    "category": b.category,
                    "weight": 1,
                }
            )
        edges.append({"source": f"book:{b.id}", "target": cat_id, "type": "belongs_to", "weight": 1.0})

    # Keep top concepts per book + any concept shared across books
    norm_counts: Dict[str, int] = defaultdict(int)
    for c in concepts:
        norm_counts[c.normalized_name] += 1

    included_concepts = set()
    per_book_taken: Dict[int, int] = defaultdict(int)

    for c in concepts:
        if q and q not in c.normalized_name and q not in book_map[c.book_id].title.lower():
            continue
        is_shared = norm_counts[c.normalized_name] >= 2
        if not is_shared and per_book_taken[c.book_id] >= 7:
            continue
        per_book_taken[c.book_id] += 1

        node_id = f"concept:{c.normalized_name}"
        if node_id not in included_concepts:
            included_concepts.add(node_id)
            nodes.append(
                {
                    "id": node_id,
                    "type": "concept",
                    "label": c.concept_name,
                    "subtitle": f"Appears in {norm_counts[c.normalized_name]} book(s)",
                    "category": c.category,
                    "normalized": c.normalized_name,
                    "shared": is_shared,
                    "weight": c.frequency,
                }
            )
        concept_to_books[c.normalized_name].append(c.book_id)
        edges.append(
            {
                "source": f"book:{c.book_id}",
                "target": node_id,
                "type": "discusses",
                "weight": c.relevance_score,
            }
        )

    shared_concepts = []
    for norm, b_ids in concept_to_books.items():
        unique_ids = list(dict.fromkeys(b_ids))
        if len(unique_ids) >= 2:
            shared_concepts.append(
                {
                    "concept": norm.title(),
                    "normalized": norm,
                    "book_count": len(unique_ids),
                    "books": [{"id": bid, "title": book_map[bid].title, "author": book_map[bid].author} for bid in unique_ids],
                }
            )
    shared_concepts.sort(key=lambda x: x["book_count"], reverse=True)

    return {
        "nodes": nodes,
        "edges": edges,
        "shared_concepts": shared_concepts[:20],
        "categories": sorted({b.category for b in books}),
    }


async def compare_perspectives(
    db: Session,
    user_id: int,
    topic: str,
    book_ids: List[int],
    pref: Optional[UserPreference],
) -> Dict[str, Any]:
    books = (
        db.query(Book)
        .filter(
            Book.user_id == user_id,
            Book.id.in_(book_ids),
            Book.is_security_sandbox == False,  # noqa: E712
        )
        .all()
    )
    if len(books) < 2:
        raise ValueError("Select at least 2 books from your library to compare perspectives.")

    per_book_findings: List[Dict[str, Any]] = []
    all_passages = []
    for b in books:
        hits = await retrieve_passages(db, user_id, topic, pref, book_ids=[b.id], top_k=3)
        all_passages.extend(hits)
        excerpts = []
        for h in hits:
            sents = split_sentences(h["content"])
            excerpts.append({
                "location": h["location"] or "Source excerpt",
                "text": " ".join(sents[:2]) if sents else h["content"][:260],
                "score": h["score"],
            })
        per_book_findings.append(
            {
                "book_id": b.id,
                "title": b.title,
                "author": b.author,
                "category": b.category,
                "match_found": bool(hits and hits[0]["score"] >= 0.08),
                "excerpts": excerpts,
            }
        )

    cfg = resolve_llm_config(pref)
    if cfg.provider == "extractive":
        lines = [
            f"### Cross-Book Comparison: *{topic}*",
            "*Synthesized directly from retrieved passages (Local Extractive Mode).* ",
            "",
        ]
        for f in per_book_findings:
            lines.append(f"**{f['title']}** (*{f['author']}*):")
            if f["excerpts"]:
                for ex in f["excerpts"][:2]:
                    lines.append(f"- {ex['text']} `({ex['location']})`")
            else:
                lines.append("- *No strong direct passage matched this topic in this book.*")
            lines.append("")
        synthesis = "\n".join(lines)
        provider_used = "extractive"
    else:
        ctx = "\n\n".join(
            f"Book: {f['title']} by {f['author']}\n" + "\n".join(f"- ({e['location']}): {e['text']}" for e in f["excerpts"])
            for f in per_book_findings
        )
        res = await generate_chat_completion(
            [
                {
                    "role": "system",
                    "content": (
                        "Compare how each author approaches the given topic based strictly on the provided excerpts. "
                        "Highlight agreements, differences in emphasis, and any genuine contradictions. Never fabricate claims."
                    ),
                },
                {"role": "user", "content": f"Topic: {topic}\n\n{ctx}"},
            ],
            cfg=cfg,
            temperature=0.2,
            max_tokens=950,
        )
        synthesis = res.content
        provider_used = res.provider_used

    return {
        "topic": topic,
        "synthesis": synthesis,
        "books": per_book_findings,
        "citations": build_citations_payload(all_passages),
        "provider_used": provider_used,
    }
