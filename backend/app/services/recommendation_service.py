from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List, Optional, Set

from sqlalchemy.orm import Session

from app.models.book import Book, DocumentChunk
from app.models.learning import BookConcept, LearningSession
from app.models.recommendation import ActivityEvent, Recommendation, RecommendationFeedback
from app.models.user import UserPreference
from app.services.embedding_service import cosine_similarity, local_embed_texts

# Curated reading catalog for external discovery suggestions (clearly marked source_type='catalog_suggestion')
CURATED_CATALOG: List[Dict[str, str]] = [
    {
        "candidate_key": "cat:atomic_habits",
        "title": "Atomic Habits",
        "author": "James Clear",
        "category": "Psychology & Habits",
        "description": "Tiny daily behavioral systems, identity-based habits, cue-craving-response-reward loops, and compounding improvement.",
    },
    {
        "candidate_key": "cat:deep_work",
        "title": "Deep Work",
        "author": "Cal Newport",
        "category": "Productivity",
        "description": "Rules for focused success in a distracted world, cognitive performance, attention residue, and deliberate scheduling.",
    },
    {
        "candidate_key": "cat:thinking_fast_slow",
        "title": "Thinking, Fast and Slow",
        "author": "Daniel Kahneman",
        "category": "Psychology & Habits",
        "description": "Dual-process cognition, heuristics, cognitive biases, prospect theory, and human judgment under uncertainty.",
    },
    {
        "candidate_key": "cat:designing_data_intensive",
        "title": "Designing Data-Intensive Applications",
        "author": "Martin Kleppmann",
        "category": "Computer Science & AI",
        "description": "Distributed systems reliability, replication, partitioning, consistency models, indexing, and stream processing.",
    },
    {
        "candidate_key": "cat:ai_engineering",
        "title": "AI Engineering",
        "author": "Chip Huyen",
        "category": "Computer Science & AI",
        "description": "Foundation models, evaluation methodologies, retrieval-augmented generation, prompt engineering, and production architecture.",
    },
    {
        "candidate_key": "cat:threat_modeling",
        "title": "Threat Modeling: Designing for Security",
        "author": "Adam Shostack",
        "category": "Cybersecurity",
        "description": "STRIDE threat analysis, attack trees, trust boundaries, risk mitigation, and secure software architecture.",
    },
    {
        "candidate_key": "cat:web_app_hackers_handbook",
        "title": "The Web Application Hacker's Handbook",
        "author": "Dafydd Stuttard & Marcus Pinto",
        "category": "Cybersecurity",
        "description": "Injection vulnerabilities, access control flaws, authentication bypasses, session management, and defensive hardening.",
    },
    {
        "candidate_key": "cat:make_it_stick",
        "title": "Make It Stick",
        "author": "Peter C. Brown et al.",
        "category": "Learning & Cognition",
        "description": "Evidence-based learning strategies: active recall, spaced repetition, interleaving, elaboration, and memory consolidation.",
    },
    {
        "candidate_key": "cat:ultralearning",
        "title": "Ultralearning",
        "author": "Scott H. Young",
        "category": "Learning & Cognition",
        "description": "Intense self-directed learning, metalearning maps, direct practice, retrieval loops, and rapid skill acquisition.",
    },
    {
        "candidate_key": "cat:range",
        "title": "Range",
        "author": "David Epstein",
        "category": "Learning & Cognition",
        "description": "Why generalists succeed in wicked environments through analogical thinking, sampling periods, and interdisciplinary transfer.",
    },
    {
        "candidate_key": "cat:meditations",
        "title": "Meditations",
        "author": "Marcus Aurelius",
        "category": "Philosophy",
        "description": "Stoic reflections on self-discipline, focus, emotional resilience, perspective, and intentional living.",
    },
    {
        "candidate_key": "cat:zero_to_one",
        "title": "Zero to One",
        "author": "Peter Thiel",
        "category": "Strategy & Business",
        "description": "Contrarian innovation, technology monopolies, vertical progress, and durable product strategy.",
    },
]


def _check_collaborative_eligibility(db: Session, user_id: int) -> Dict[str, Any]:
    """Honestly determine whether enough multi-user interaction data exists for collaborative filtering."""
    all_fb = db.query(RecommendationFeedback).all()
    by_user: Dict[int, Set[str]] = {}
    for fb in all_fb:
        if fb.feedback_type in ("like", "save", "mark_read") or (fb.rating and fb.rating >= 4):
            by_user.setdefault(fb.user_id, set()).add(fb.candidate_key)

    other_users = [uid for uid, items in by_user.items() if uid != user_id and len(items) >= 2]
    my_items = by_user.get(user_id, set())

    if len(other_users) < 2 or len(my_items) < 1:
        return {
            "active": False,
            "reason": (
                f"Insufficient multi-user interaction data ({len(by_user)} active user(s) with feedback). "
                "Using hybrid content-based, metadata, embedding similarity, and explicit feedback ranking."
            ),
            "boosts": {},
        }

    # Compute Jaccard user similarity
    boosts: Dict[str, float] = {}
    for other_id in other_users:
        other_items = by_user[other_id]
        inter = len(my_items & other_items)
        union = len(my_items | other_items)
        if inter == 0 or union == 0:
            continue
        sim = inter / union
        for key in other_items - my_items:
            boosts[key] = max(boosts.get(key, 0.0), sim)

    return {
        "active": bool(boosts),
        "reason": (
            f"Collaborative filtering active across {len(other_users)} peer user profile(s)."
            if boosts
            else "Peer profiles exist, but no overlapping liked items yet — relying on content & embeddings."
        ),
        "boosts": boosts,
    }


def generate_hybrid_recommendations(
    db: Session,
    user_id: int,
    pref: Optional[UserPreference],
    limit: int = 10,
) -> Dict[str, Any]:
    """Compute real hybrid recommendations from stored user library, concepts, activity & feedback."""
    user_books = (
        db.query(Book)
        .filter(Book.user_id == user_id, Book.is_security_sandbox == False)  # noqa: E712
        .all()
    )
    user_concepts = (
        db.query(BookConcept)
        .filter(BookConcept.user_id == user_id)
        .order_by(BookConcept.relevance_score.desc())
        .limit(40)
        .all()
    )
    sessions = db.query(LearningSession).filter(LearningSession.user_id == user_id).all()
    events = (
        db.query(ActivityEvent)
        .filter(ActivityEvent.user_id == user_id)
        .order_by(ActivityEvent.created_at.desc())
        .limit(100)
        .all()
    )
    feedback_rows = db.query(RecommendationFeedback).filter(RecommendationFeedback.user_id == user_id).all()

    fb_map: Dict[str, Dict[str, Any]] = {}
    for fb in feedback_rows:
        entry = fb_map.setdefault(fb.candidate_key, {"liked": False, "disliked": False, "saved": False, "read": False, "rating": None})
        if fb.feedback_type == "like":
            entry["liked"] = True
            entry["disliked"] = False
        elif fb.feedback_type == "dislike":
            entry["disliked"] = True
            entry["liked"] = False
        elif fb.feedback_type == "save":
            entry["saved"] = True
        elif fb.feedback_type == "mark_read":
            entry["read"] = True
        elif fb.feedback_type == "rate" and fb.rating:
            entry["rating"] = fb.rating

    # Build user interest profile text from REAL stored data
    interests = list(pref.interests or []) if pref else []
    pref_cats = list(pref.preferred_categories or []) if pref else []
    book_cats = Counter(b.category for b in user_books if b.category)
    top_topics = [c.concept_name for c in user_concepts[:15]] + [s.topic for s in sessions[:10]]
    event_topics = [e.topic for e in events if e.topic][:15]

    profile_parts = (
        interests * 2
        + pref_cats * 2
        + [b.category for b in user_books]
        + [b.title for b in user_books[:8]]
        + top_topics
        + event_topics
    )
    profile_text = " ".join(p for p in profile_parts if p).strip()
    has_profile_signal = bool(profile_text)

    if not profile_text:
        profile_text = "learning psychology productivity computer science cybersecurity philosophy"

    profile_vec = local_embed_texts([profile_text])[0]
    collab = _check_collaborative_eligibility(db, user_id)

    # Candidate pool: user's unread/library books + curated external catalog excluding exact titles already owned
    owned_titles = {b.title.strip().lower() for b in user_books}
    candidates: List[Dict[str, Any]] = []

    for b in user_books:
        if b.processing_status != "completed":
            continue
        concepts_for_book = [c.concept_name for c in user_concepts if c.book_id == b.id][:8]
        sample_chunk = db.query(DocumentChunk).filter(DocumentChunk.book_id == b.id).first()
        text_repr = f"{b.title} {b.author} {b.category} {b.description} {' '.join(concepts_for_book)} {(sample_chunk.content[:400] if sample_chunk else '')}"
        candidates.append(
            {
                "candidate_key": f"book:{b.id}",
                "book_id": b.id,
                "title": b.title,
                "author": b.author,
                "category": b.category,
                "description": b.description or f"In your library · {b.word_count:,} words across {b.chapter_count} section(s).",
                "text": text_repr,
                "source_type": "library_book",
                "is_read": b.is_read,
            }
        )

    for item in CURATED_CATALOG:
        if item["title"].strip().lower() in owned_titles:
            continue
        candidates.append(
            {
                "candidate_key": item["candidate_key"],
                "book_id": None,
                "title": item["title"],
                "author": item["author"],
                "category": item["category"],
                "description": item["description"],
                "text": f"{item['title']} {item['author']} {item['category']} {item['description']}",
                "source_type": "catalog_suggestion",
                "is_read": False,
            }
        )

    # Vectorize all candidates in one batch
    cand_vecs = local_embed_texts([c["text"] for c in candidates]) if candidates else []

    scored_results: List[Dict[str, Any]] = []
    for cand, vec in zip(candidates, cand_vecs):
        key = cand["candidate_key"]
        fb = fb_map.get(key, {})

        emb_sim = max(0.0, cosine_similarity(profile_vec, vec))
        # Category / metadata match
        cat_match = 0.0
        reasons: List[str] = []
        if cand["category"] in pref_cats:
            cat_match += 0.25
            reasons.append(f"matches your preferred category ({cand['category']})")
        elif cand["category"] in book_cats:
            cat_match += 0.2
            reasons.append(f"connects with your {cand['category']} books")

        # Content-based keyword overlap against top explored topics
        cand_lower = cand["text"].lower()
        topic_hits = [t for t in dict.fromkeys(top_topics + interests) if len(t) >= 4 and t.lower() in cand_lower]
        content_sim = min(0.3, len(topic_hits) * 0.08)
        if topic_hits:
            reasons.append(f"relates to {', '.join(topic_hits[:2])}")

        fb_boost = 0.0
        if fb.get("liked"):
            fb_boost += 0.15
        if fb.get("saved"):
            fb_boost += 0.08
        if fb.get("rating"):
            fb_boost += (fb["rating"] - 3) * 0.06
        if fb.get("disliked"):
            fb_boost -= 0.45

        collab_sig = float(collab["boosts"].get(key, 0.0)) * 0.2
        if collab_sig > 0:
            reasons.append("liked by readers with overlapping interests")

        # Library books not yet read get slight prioritization for continued learning
        if cand["source_type"] == "library_book" and not cand.get("is_read"):
            cat_match += 0.05

        total_score = round(max(0.0, min(1.0, emb_sim * 0.55 + cat_match + content_sim + fb_boost + collab_sig)), 3)

        if not has_profile_signal:
            reason_text = f"Curated starter title in {cand['category']}. Upload books or select interests in Settings to personalize recommendations."
        elif reasons:
            reason_text = f"Recommended because it {'; '.join(reasons[:2])}."
        else:
            reason_text = f"Recommended via semantic embedding similarity ({emb_sim:.2f}) with your reading profile."

        scored_results.append(
            {
                **cand,
                "score": total_score,
                "score_breakdown": {
                    "embedding_sim": round(emb_sim, 3),
                    "metadata_match": round(cat_match, 3),
                    "content_sim": round(content_sim, 3),
                    "user_feedback_boost": round(fb_boost, 3),
                    "collaborative_signal": round(collab_sig, 3),
                },
                "reason": reason_text,
                "collaborative_active": collab["active"],
                "user_feedback": fb,
            }
        )

    scored_results.sort(key=lambda x: x["score"], reverse=True)
    top_items = scored_results[:limit]

    # Persist latest recommendations snapshot honestly
    db.query(Recommendation).filter(Recommendation.user_id == user_id).delete()
    for item in top_items:
        db.add(
            Recommendation(
                user_id=user_id,
                book_id=item["book_id"],
                candidate_key=item["candidate_key"],
                title=item["title"],
                author=item["author"],
                category=item["category"],
                description=item["description"],
                score=item["score"],
                score_breakdown=item["score_breakdown"],
                reason=item["reason"],
                source_type=item["source_type"],
                collaborative_active=item["collaborative_active"],
            )
        )
    db.commit()

    return {
        "recommendations": top_items,
        "collaborative_status": {
            "active": collab["active"],
            "reason": collab["reason"],
        },
        "profile_signals_used": {
            "books_count": len(user_books),
            "concepts_count": len(user_concepts),
            "sessions_count": len(sessions),
            "interests_count": len(interests),
            "feedback_count": len(feedback_rows),
        },
    }
