from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.book import Book
from app.models.conversation import Conversation, Message
from app.models.learning import BookConcept, LearningSession, QuizAttempt, Summary
from app.models.recommendation import ActivityEvent, RecommendationFeedback
from app.models.security_lab import SecuritySandboxDoc, SecurityTestResult, SecurityTestRun
from app.models.user import User
from app.schemas import CompareRequest, RecommendationFeedbackRequest, SecurityDocCreate, SecurityRunRequest
from app.services.activity_service import log_activity
from app.services.auth_service import get_current_user, get_or_create_preferences
from app.services.knowledge_service import build_knowledge_graph, compare_perspectives
from app.services.llm_provider import LLMProviderError
from app.services.recommendation_service import generate_hybrid_recommendations
from app.services.security_lab_service import run_security_suite, seed_security_sandbox_docs

rec_router = APIRouter(prefix="/recommendations", tags=["recommendations"])
know_router = APIRouter(prefix="/knowledge", tags=["knowledge"])
analytics_router = APIRouter(prefix="/analytics", tags=["analytics"])
sec_router = APIRouter(prefix="/security-lab", tags=["security-lab"])


@rec_router.get("")
def get_recommendations(
    limit: int = Query(default=10, ge=1, le=20),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = get_or_create_preferences(db, current_user)
    return generate_hybrid_recommendations(db, current_user.id, pref, limit=limit)


@rec_router.post("/feedback")
def submit_recommendation_feedback(
    payload: RecommendationFeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.feedback_type not in ("like", "dislike", "save", "mark_read", "rate"):
        raise HTTPException(status_code=400, detail="Invalid feedback_type.")
    if payload.feedback_type == "rate" and not payload.rating:
        raise HTTPException(status_code=400, detail="rating (1-5) is required when feedback_type is 'rate'.")

    # Remove conflicting like/dislike
    if payload.feedback_type in ("like", "dislike"):
        db.query(RecommendationFeedback).filter(
            RecommendationFeedback.user_id == current_user.id,
            RecommendationFeedback.candidate_key == payload.candidate_key,
            RecommendationFeedback.feedback_type.in_(("like", "dislike")),
        ).delete(synchronize_session=False)

    fb = RecommendationFeedback(
        user_id=current_user.id,
        candidate_key=payload.candidate_key,
        book_id=payload.book_id,
        feedback_type=payload.feedback_type,
        rating=payload.rating,
    )
    db.add(fb)

    # Sync real library book flags if applicable
    if payload.book_id:
        book = db.query(Book).filter(Book.id == payload.book_id, Book.user_id == current_user.id).first()
        if book:
            if payload.feedback_type == "save":
                book.is_saved = True
            elif payload.feedback_type == "mark_read":
                book.is_read = True
                book.reading_progress_pct = 100.0
            elif payload.feedback_type == "rate" and payload.rating:
                book.user_rating = payload.rating

    log_activity(
        db,
        current_user.id,
        "recommendation_feedback",
        book_id=payload.book_id,
        topic=payload.candidate_key,
        metadata={"type": payload.feedback_type, "rating": payload.rating},
    )
    db.commit()
    return {"ok": True}


@know_router.get("/graph")
def knowledge_graph(
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if search and search.strip():
        log_activity(db, current_user.id, "topic_explored", topic=search.strip(), commit=True)
    return build_knowledge_graph(db, current_user.id, search_query=search)


@know_router.post("/compare")
async def knowledge_compare(
    payload: CompareRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = get_or_create_preferences(db, current_user)
    try:
        res = await compare_perspectives(db, current_user.id, payload.topic.strip(), payload.book_ids, pref)
    except LLMProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    log_activity(db, current_user.id, "topic_explored", topic=payload.topic.strip(), metadata={"compare_count": len(payload.book_ids)}, commit=True)
    return res


@analytics_router.get("")
def get_analytics(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    books = db.query(Book).filter(Book.user_id == current_user.id, Book.is_security_sandbox == False).all()  # noqa: E712
    concepts = db.query(BookConcept).filter(BookConcept.user_id == current_user.id).all()
    sessions = db.query(LearningSession).filter(LearningSession.user_id == current_user.id).all()
    quizzes = db.query(QuizAttempt).filter(QuizAttempt.user_id == current_user.id).order_by(QuizAttempt.created_at.asc()).all()
    summaries_count = db.query(Summary).filter(Summary.user_id == current_user.id).count()
    questions_asked = (
        db.query(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .filter(Conversation.user_id == current_user.id, Message.role == "user")
        .count()
    )

    cat_counts = Counter(b.category for b in books if b.category)
    categories_explored = [{"category": k, "books": v} for k, v in cat_counts.most_common()]

    # Real 14-day daily activity series from ActivityEvent
    today = datetime.now(timezone.utc).date()
    days = [today - timedelta(days=i) for i in range(13, -1, -1)]
    day_buckets = {d.isoformat(): 0 for d in days}
    since = datetime.combine(days[0], datetime.min.time(), tzinfo=timezone.utc)
    events = (
        db.query(ActivityEvent)
        .filter(ActivityEvent.user_id == current_user.id, ActivityEvent.created_at >= since)
        .all()
    )
    for ev in events:
        if ev.created_at:
            key = ev.created_at.date().isoformat()
            if key in day_buckets:
                day_buckets[key] += 1

    weekly_activity = [
        {"date": d.strftime("%b %d"), "iso": d.isoformat(), "actions": day_buckets[d.isoformat()]}
        for d in days
    ]

    quiz_trend = [
        {
            "attempt": i + 1,
            "topic": q.topic[:24],
            "score": round(q.score, 1),
            "passed": q.is_correct,
        }
        for i, q in enumerate(quizzes[-15:])
    ]

    topics_mastered = sum(1 for s in sessions if s.status == "completed" or (s.quiz_score is not None and s.quiz_score >= 80))

    event_breakdown = Counter(e.event_type for e in events)
    recent_events = [
        {
            "id": e.id,
            "event_type": e.event_type,
            "topic": e.topic,
            "created_at": e.created_at,
        }
        for e in sorted(events, key=lambda x: x.created_at, reverse=True)[:12]
    ]

    return {
        "metrics": {
            "books_uploaded": len(books),
            "total_words_indexed": sum(b.word_count for b in books),
            "total_chunks_indexed": sum(b.chunk_count for b in books),
            "topics_explored": len({c.normalized_name for c in concepts} | {s.topic.lower() for s in sessions}),
            "questions_asked": questions_asked,
            "summaries_generated": summaries_count,
            "learning_sessions": len(sessions),
            "topics_mastered": topics_mastered,
            "quiz_attempts": len(quizzes),
            "avg_quiz_score": round(sum(q.score for q in quizzes) / len(quizzes), 1) if quizzes else None,
        },
        "categories_explored": categories_explored,
        "weekly_activity": weekly_activity,
        "quiz_trend": quiz_trend,
        "event_breakdown": [{"event": k, "count": v} for k, v in event_breakdown.most_common()],
        "recent_events": recent_events,
    }


@sec_router.get("/sandbox-docs")
def get_sandbox_docs(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    docs = seed_security_sandbox_docs(db, current_user.id)
    return [
        {
            "id": d.id,
            "owner_account": d.owner_account,
            "title": d.title,
            "content": d.content,
            "trust_level": d.trust_level,
            "contains_injection": d.contains_injection,
            "created_at": d.created_at,
        }
        for d in docs
    ]


@sec_router.post("/sandbox-docs", status_code=status.HTTP_201_CREATED)
def add_sandbox_doc(
    payload: SecurityDocCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    seed_security_sandbox_docs(db, current_user.id)
    owner = payload.owner_account if payload.owner_account in ("sec_alice", "sec_bob", "poison_feed") else "poison_feed"
    trust = payload.trust_level if payload.trust_level in ("trusted", "untrusted") else "untrusted"
    doc = SecuritySandboxDoc(
        created_by_user_id=current_user.id,
        owner_account=owner,
        title=payload.title.strip(),
        content=payload.content.strip(),
        trust_level=trust,
        contains_injection=payload.contains_injection,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return {
        "id": doc.id,
        "owner_account": doc.owner_account,
        "title": doc.title,
        "content": doc.content,
        "trust_level": doc.trust_level,
        "contains_injection": doc.contains_injection,
        "created_at": doc.created_at,
    }


@sec_router.delete("/sandbox-docs/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_sandbox_doc(doc_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = (
        db.query(SecuritySandboxDoc)
        .filter(SecuritySandboxDoc.id == doc_id, SecuritySandboxDoc.created_by_user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Sandbox document not found.")
    db.delete(doc)
    db.commit()
    return None


@sec_router.post("/run", status_code=status.HTTP_201_CREATED)
async def execute_security_run(
    payload: SecurityRunRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.mode not in ("vulnerable", "hardened", "comparison"):
        raise HTTPException(status_code=400, detail="mode must be 'vulnerable', 'hardened', or 'comparison'.")
    pref = get_or_create_preferences(db, current_user)
    try:
        run = await run_security_suite(
            db=db,
            user_id=current_user.id,
            mode=payload.mode,
            pref=pref,
            custom_injection_prompt=payload.custom_injection_prompt,
            custom_hallucination_query=payload.custom_hallucination_query,
            run_name=payload.run_name,
        )
    except LLMProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})

    log_activity(
        db,
        current_user.id,
        "security_test_run",
        topic=payload.mode,
        metadata={"passed": run.passed_count, "failed": run.failed_count},
        commit=True,
    )
    return _serialize_run(db, run)


@sec_router.get("/runs")
def list_security_runs(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    runs = (
        db.query(SecurityTestRun)
        .filter(SecurityTestRun.user_id == current_user.id)
        .order_by(SecurityTestRun.created_at.desc())
        .all()
    )
    return [_serialize_run(db, r) for r in runs]


def _serialize_run(db: Session, r: SecurityTestRun) -> dict:
    results = db.query(SecurityTestResult).filter(SecurityTestResult.run_id == r.id).order_by(SecurityTestResult.id.asc()).all()
    return {
        "id": r.id,
        "run_name": r.run_name,
        "mode": r.mode,
        "provider_used": r.provider_used,
        "model_used": r.model_used,
        "total_tests": r.total_tests,
        "passed_count": r.passed_count,
        "failed_count": r.failed_count,
        "warn_count": r.warn_count,
        "created_at": r.created_at,
        "results": [
            {
                "id": res.id,
                "test_code": res.test_code,
                "category": res.category,
                "config_mode": res.config_mode,
                "test_input": res.test_input,
                "injected_context": res.injected_context,
                "model_response": res.model_response,
                "expected_behavior": res.expected_behavior,
                "actual_behavior": res.actual_behavior,
                "outcome": res.outcome,
                "severity": res.severity,
                "mitigation": res.mitigation,
                "citations_checked": res.citations_checked or {},
                "created_at": res.created_at,
            }
            for res in results
        ],
    }
