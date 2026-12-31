from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.book import Book
from app.models.learning import LearningSession, QuizAttempt, Summary
from app.models.user import User
from app.schemas import QuizSubmitRequest, SummaryGenerateRequest, TeachAdvanceRequest, TeachSessionCreate
from app.services.activity_service import log_activity
from app.services.auth_service import get_current_user, get_or_create_preferences
from app.services.llm_provider import LLMProviderError
from app.services.summary_service import generate_book_summary, render_summary_pdf_bytes
from app.services.teach_service import evaluate_quiz_answer, generate_stage_content

teach_router = APIRouter(prefix="/teach", tags=["teach"])
summary_router = APIRouter(prefix="/summaries", tags=["summaries"])


def _owned_book(db: Session, book_id: int, user_id: int) -> Book:
    b = db.query(Book).filter(Book.id == book_id, Book.user_id == user_id, Book.is_security_sandbox == False).first()  # noqa: E712
    if not b:
        raise HTTPException(status_code=404, detail="Book not found.")
    return b


def _serialize_session(s: LearningSession, book_title: str = "") -> dict:
    return {
        "id": s.id,
        "book_id": s.book_id,
        "book_title": book_title,
        "topic": s.topic,
        "difficulty": s.difficulty,
        "current_stage": s.current_stage,
        "status": s.status,
        "stage_contents": s.stage_contents or {},
        "user_feedback": s.user_feedback or [],
        "quiz_score": s.quiz_score,
        "completed_at": s.completed_at,
        "started_at": s.started_at,
        "updated_at": s.updated_at,
    }


@teach_router.get("/sessions")
def list_sessions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sessions = (
        db.query(LearningSession)
        .filter(LearningSession.user_id == current_user.id)
        .order_by(LearningSession.updated_at.desc())
        .all()
    )
    b_map = {b.id: b.title for b in db.query(Book).filter(Book.user_id == current_user.id).all()}
    return [_serialize_session(s, b_map.get(s.book_id, "Book")) for s in sessions]


@teach_router.post("/sessions", status_code=status.HTTP_201_CREATED)
async def create_session(
    payload: TeachSessionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    book = _owned_book(db, payload.book_id, current_user.id)
    if book.processing_status != "completed":
        raise HTTPException(status_code=400, detail="Book processing must be completed before starting a Teach Me session.")
    diff = payload.difficulty if payload.difficulty in ("beginner", "intermediate", "advanced") else "beginner"
    pref = get_or_create_preferences(db, current_user)

    try:
        stage1 = await generate_stage_content(db, current_user.id, book, payload.topic.strip(), 1, diff, pref)
    except LLMProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})

    session = LearningSession(
        user_id=current_user.id,
        book_id=book.id,
        topic=payload.topic.strip(),
        difficulty=diff,
        current_stage=1,
        status="in_progress",
        stage_contents={"1": stage1},
        user_feedback=[],
    )
    db.add(session)
    log_activity(db, current_user.id, "learning_stage", book_id=book.id, topic=payload.topic.strip(), metadata={"stage": 1})
    db.commit()
    db.refresh(session)
    return _serialize_session(session, book.title)


@teach_router.get("/sessions/{session_id}")
def get_session(session_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(LearningSession).filter(LearningSession.id == session_id, LearningSession.user_id == current_user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Learning session not found.")
    book = db.query(Book).filter(Book.id == s.book_id).first()
    attempts = db.query(QuizAttempt).filter(QuizAttempt.session_id == s.id).order_by(QuizAttempt.created_at.desc()).all()
    data = _serialize_session(s, book.title if book else "Book")
    data["quiz_attempts"] = [
        {
            "id": a.id,
            "question": a.question,
            "user_answer": a.user_answer,
            "is_correct": a.is_correct,
            "score": a.score,
            "feedback": a.feedback,
            "created_at": a.created_at,
        }
        for a in attempts
    ]
    return data


@teach_router.post("/sessions/{session_id}/stage")
async def advance_stage(
    session_id: int,
    payload: TeachAdvanceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s = db.query(LearningSession).filter(LearningSession.id == session_id, LearningSession.user_id == current_user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Learning session not found.")
    book = _owned_book(db, s.book_id, current_user.id)
    if payload.difficulty and payload.difficulty in ("beginner", "intermediate", "advanced"):
        s.difficulty = payload.difficulty

    fb_list = list(s.user_feedback or [])
    if payload.feedback and payload.feedback.strip():
        fb_list.append({"stage": s.current_stage, "text": payload.feedback.strip(), "at": datetime.now(timezone.utc).isoformat()})
        s.user_feedback = fb_list

    pref = get_or_create_preferences(db, current_user)
    try:
        content = await generate_stage_content(
            db,
            current_user.id,
            book,
            s.topic,
            payload.stage,
            s.difficulty,
            pref,
            prior_feedback=payload.feedback,
            last_quiz_score=s.quiz_score,
            prior_stages=s.stage_contents or {},
        )
    except LLMProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})

    stages = dict(s.stage_contents or {})
    stages[str(payload.stage)] = content
    s.stage_contents = stages
    s.current_stage = payload.stage
    s.updated_at = datetime.now(timezone.utc)
    log_activity(db, current_user.id, "learning_stage", book_id=book.id, topic=s.topic, metadata={"stage": payload.stage})
    db.commit()
    db.refresh(s)
    return _serialize_session(s, book.title)


@teach_router.post("/sessions/{session_id}/quiz")
async def submit_quiz(
    session_id: int,
    payload: QuizSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s = db.query(LearningSession).filter(LearningSession.id == session_id, LearningSession.user_id == current_user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Learning session not found.")
    book = _owned_book(db, s.book_id, current_user.id)
    stage4 = (s.stage_contents or {}).get("4") or {}
    question = stage4.get("quiz_question") or f"Explain {s.topic} based on {book.title}."
    expected = stage4.get("expected_key_points") or []
    pref = get_or_create_preferences(db, current_user)
    try:
        attempt = await evaluate_quiz_answer(db, s, book, question, payload.user_answer.strip(), expected, pref)
    except LLMProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})
    log_activity(
        db, current_user.id, "quiz_completed", book_id=book.id, topic=s.topic, metadata={"score": attempt.score, "passed": attempt.is_correct}, commit=True
    )
    return {
        "id": attempt.id,
        "question": attempt.question,
        "user_answer": attempt.user_answer,
        "is_correct": attempt.is_correct,
        "score": attempt.score,
        "feedback": attempt.feedback,
        "created_at": attempt.created_at,
    }


@teach_router.post("/sessions/{session_id}/complete")
def complete_session(session_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.query(LearningSession).filter(LearningSession.id == session_id, LearningSession.user_id == current_user.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Learning session not found.")
    s.status = "completed"
    s.completed_at = datetime.now(timezone.utc)
    s.updated_at = datetime.now(timezone.utc)
    book = db.query(Book).filter(Book.id == s.book_id).first()
    db.commit()
    db.refresh(s)
    return _serialize_session(s, book.title if book else "Book")


@summary_router.get("")
def list_summaries(
    book_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Summary).filter(Summary.user_id == current_user.id)
    if book_id:
        q = q.filter(Summary.book_id == book_id)
    items = q.order_by(Summary.created_at.desc()).all()
    b_map = {b.id: b.title for b in db.query(Book).filter(Book.user_id == current_user.id).all()}
    return [
        {
            "id": x.id,
            "book_id": x.book_id,
            "book_title": b_map.get(x.book_id, "Book"),
            "chapter_id": x.chapter_id,
            "summary_type": x.summary_type,
            "title": x.title,
            "content_markdown": x.content_markdown,
            "structured_data": x.structured_data or {},
            "source_citations": x.source_citations or [],
            "provider_used": x.provider_used,
            "model_used": x.model_used,
            "is_extractive_mode": x.is_extractive_mode,
            "created_at": x.created_at,
        }
        for x in items
    ]


@summary_router.post("/generate", status_code=status.HTTP_201_CREATED)
async def create_summary(
    payload: SummaryGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    book = _owned_book(db, payload.book_id, current_user.id)
    pref = get_or_create_preferences(db, current_user)
    try:
        rec = await generate_book_summary(db, current_user.id, book, payload.summary_type, pref, payload.chapter_id)
    except LLMProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    log_activity(db, current_user.id, "summary_generated", book_id=book.id, topic=payload.summary_type, commit=True)
    return {
        "id": rec.id,
        "book_id": rec.book_id,
        "book_title": book.title,
        "chapter_id": rec.chapter_id,
        "summary_type": rec.summary_type,
        "title": rec.title,
        "content_markdown": rec.content_markdown,
        "structured_data": rec.structured_data or {},
        "source_citations": rec.source_citations or [],
        "provider_used": rec.provider_used,
        "model_used": rec.model_used,
        "is_extractive_mode": rec.is_extractive_mode,
        "created_at": rec.created_at,
    }


@summary_router.get("/{summary_id}/export")
def export_summary(
    summary_id: int,
    fmt: str = Query(default="md", pattern="^(md|pdf)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.query(Summary).filter(Summary.id == summary_id, Summary.user_id == current_user.id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Summary not found.")
    slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in rec.title.lower())[:50]

    if fmt == "md":
        md = f"# {rec.title}\n\n*Generated by BookMentor AI ({rec.provider_used} / {rec.model_used})*\n\n{rec.content_markdown}\n"
        return Response(
            content=md.encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{slug}.md"'},
        )

    pdf_bytes = render_summary_pdf_bytes(rec)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{slug}.pdf"'},
    )


@summary_router.delete("/{summary_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_summary(summary_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rec = db.query(Summary).filter(Summary.id == summary_id, Summary.user_id == current_user.id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Summary not found.")
    db.delete(rec)
    db.commit()
    return None
