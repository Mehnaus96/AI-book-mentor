from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rate_limit import client_ip, rate_limiter
from app.core.security import create_access_token, encrypt_secret
from app.db.session import get_db
from app.models.book import Book
from app.models.conversation import Message
from app.models.learning import BookConcept, LearningSession, QuizAttempt
from app.models.recommendation import ActivityEvent
from app.models.user import User
from app.schemas import AuthResponse, LoginRequest, PreferencesOut, PreferencesUpdate, RegisterRequest, UserOut
from app.services.auth_service import (
    authenticate_user,
    get_current_user,
    get_or_create_preferences,
    register_user,
)
from app.services.llm_provider import resolve_llm_config, test_llm_connection

router = APIRouter(prefix="/auth", tags=["auth"])
prefs_router = APIRouter(prefix="/preferences", tags=["preferences"])
dash_router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    rate_limiter.check(f"auth:{client_ip(request)}", settings.AUTH_RATE_LIMIT_PER_MINUTE)
    user = register_user(db, payload.email, payload.full_name, payload.password)
    token = create_access_token(str(user.id), {"email": user.email, "role": user.role})
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    rate_limiter.check(f"auth:{client_ip(request)}", settings.AUTH_RATE_LIMIT_PER_MINUTE)
    user = authenticate_user(db, payload.email, payload.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email address or password.",
        )
    token = create_access_token(str(user.id), {"email": user.email, "role": user.role})
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)


def _to_prefs_out(pref) -> PreferencesOut:
    return PreferencesOut(
        interests=list(pref.interests or []),
        preferred_categories=list(pref.preferred_categories or []),
        llm_provider=pref.llm_provider,
        llm_base_url=pref.llm_base_url or "",
        llm_model=pref.llm_model or "gpt-4o-mini",
        has_api_key=bool(pref.llm_api_key_encrypted),
        allow_external_llm=bool(pref.allow_external_llm),
        embedding_provider=pref.embedding_provider,
        embedding_model=pref.embedding_model,
        reading_goal_minutes=pref.reading_goal_minutes,
        theme_density=pref.theme_density,
    )


@prefs_router.get("", response_model=PreferencesOut)
def get_preferences(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = get_or_create_preferences(db, current_user)
    return _to_prefs_out(pref)


@prefs_router.put("", response_model=PreferencesOut)
def update_preferences(
    payload: PreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = get_or_create_preferences(db, current_user)
    if payload.interests is not None:
        pref.interests = [i.strip() for i in payload.interests if i.strip()][:25]
    if payload.preferred_categories is not None:
        pref.preferred_categories = [c.strip() for c in payload.preferred_categories if c.strip()][:20]
    if payload.llm_provider is not None:
        if payload.llm_provider not in ("extractive", "openai", "ollama"):
            raise HTTPException(status_code=400, detail="llm_provider must be 'extractive', 'openai', or 'ollama'.")
        pref.llm_provider = payload.llm_provider
    if payload.llm_base_url is not None:
        pref.llm_base_url = payload.llm_base_url.strip()
    if payload.llm_model is not None:
        pref.llm_model = payload.llm_model.strip()
    if payload.clear_api_key:
        pref.llm_api_key_encrypted = ""
    elif payload.llm_api_key is not None and payload.llm_api_key.strip():
        pref.llm_api_key_encrypted = encrypt_secret(payload.llm_api_key.strip())
    if payload.allow_external_llm is not None:
        pref.allow_external_llm = payload.allow_external_llm
    if payload.embedding_provider is not None:
        if payload.embedding_provider not in ("local_hash", "openai", "ollama"):
            raise HTTPException(status_code=400, detail="Invalid embedding_provider.")
        pref.embedding_provider = payload.embedding_provider
    if payload.embedding_model is not None:
        pref.embedding_model = payload.embedding_model.strip()
    if payload.reading_goal_minutes is not None:
        pref.reading_goal_minutes = payload.reading_goal_minutes
    if payload.theme_density is not None:
        pref.theme_density = payload.theme_density
    db.commit()
    db.refresh(pref)
    return _to_prefs_out(pref)


@prefs_router.post("/test-llm")
async def test_llm(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = get_or_create_preferences(db, current_user)
    cfg = resolve_llm_config(pref)
    try:
        return await test_llm_connection(cfg)
    except Exception as exc:
        code = getattr(exc, "code", "llm_error")
        msg = getattr(exc, "message", str(exc))
        status_code = getattr(exc, "status_code", 502)
        raise HTTPException(status_code=status_code, detail={"code": code, "message": msg})


@dash_router.get("")
def get_dashboard(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models.conversation import Conversation
    from app.services.recommendation_service import generate_hybrid_recommendations

    books = (
        db.query(Book)
        .filter(Book.user_id == current_user.id, Book.is_security_sandbox == False)  # noqa: E712
        .order_by(Book.updated_at.desc())
        .all()
    )
    sessions = (
        db.query(LearningSession)
        .filter(LearningSession.user_id == current_user.id)
        .order_by(LearningSession.updated_at.desc())
        .all()
    )
    conversations = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .limit(5)
        .all()
    )
    questions_count = (
        db.query(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .filter(Conversation.user_id == current_user.id, Message.role == "user")
        .count()
    )
    quiz_attempts = db.query(QuizAttempt).filter(QuizAttempt.user_id == current_user.id).all()
    avg_quiz = (
        round(sum(q.score for q in quiz_attempts) / len(quiz_attempts), 1) if quiz_attempts else None
    )
    concepts = (
        db.query(BookConcept)
        .filter(BookConcept.user_id == current_user.id)
        .order_by(BookConcept.relevance_score.desc())
        .limit(12)
        .all()
    )
    recent_books = sorted(
        books,
        key=lambda b: (b.last_accessed_at or b.updated_at),
        reverse=True,
    )[:4]

    avg_reading_progress = (
        round(sum(b.reading_progress_pct for b in books) / len(books), 1) if books else 0.0
    )

    pref = get_or_create_preferences(db, current_user)
    rec_bundle = generate_hybrid_recommendations(db, current_user.id, pref, limit=3)

    # Strictly evidence-based Daily Learning Insight (NO fabricated claims!)
    daily_insight: str
    if not books:
        daily_insight = (
            "Your library is currently empty. Upload a PDF, EPUB, TXT, or Markdown book — or import the curated "
            "starter study guides in My Library — to unlock semantic search, insights, and guided tutoring."
        )
    elif sessions:
        latest_s = sessions[0]
        src_book = next((b for b in books if b.id == latest_s.book_id), None)
        b_name = src_book.title if src_book else "your library"
        top_rec = rec_bundle["recommendations"][0] if rec_bundle["recommendations"] else None
        if top_rec and top_rec["title"] != b_name:
            daily_insight = (
                f"You recently explored '{latest_s.topic}' in {b_name} (Stage {latest_s.current_stage}/5). "
                f"You may also find '{top_rec['title']}' valuable — {top_rec['reason'].replace('Recommended because it ', 'it ')}"
            )
        else:
            daily_insight = (
                f"You recently explored '{latest_s.topic}' in {b_name} (Stage {latest_s.current_stage}/5). "
                "Continue to Stage 5 to lock the concept in through a practical exercise."
            )
    elif concepts:
        top_c = concepts[0]
        c_book = next((b for b in books if b.id == top_c.book_id), None)
        daily_insight = (
            f"Your library contains {len(books)} book(s) and {len(concepts)} indexed core concepts. "
            f"A recurring theme in {c_book.title if c_book else 'your collection'} is '{top_c.concept_name}' — "
            "try launching a 5-stage Teach Me session on it."
        )
    else:
        daily_insight = (
            f"You have {len(books)} book(s) in your library. Ask a question in AI Book Assistant "
            "or generate a summary to begin building your personalized learning graph."
        )

    # Recent conversation previews
    convo_list = []
    for c in conversations:
        msg_count = db.query(Message).filter(Message.conversation_id == c.id).count()
        convo_list.append(
            {
                "id": c.id,
                "title": c.title,
                "scope_mode": c.scope_mode,
                "message_count": msg_count,
                "updated_at": c.updated_at,
            }
        )

    # Active sessions for Continue Learning
    book_titles = {b.id: b.title for b in books}
    continue_learning = [
        {
            "id": s.id,
            "book_id": s.book_id,
            "book_title": book_titles.get(s.book_id, "Book"),
            "topic": s.topic,
            "difficulty": s.difficulty,
            "current_stage": s.current_stage,
            "status": s.status,
            "quiz_score": s.quiz_score,
            "updated_at": s.updated_at,
        }
        for s in sessions[:4]
    ]

    recent_topics = list(dict.fromkeys([s.topic for s in sessions[:6]] + [c.concept_name for c in concepts[:8]]))[:10]

    # 7-day activity count
    since_7d = datetime.now(timezone.utc) - timedelta(days=7)
    weekly_events = (
        db.query(ActivityEvent)
        .filter(ActivityEvent.user_id == current_user.id, ActivityEvent.created_at >= since_7d)
        .count()
    )

    return {
        "stats": {
            "total_books": len(books),
            "completed_books": sum(1 for b in books if b.processing_status == "completed"),
            "learning_sessions": len(sessions),
            "completed_sessions": sum(1 for s in sessions if s.status == "completed"),
            "questions_asked": questions_count,
            "avg_reading_progress": avg_reading_progress,
            "avg_quiz_score": avg_quiz,
            "weekly_actions": weekly_events,
        },
        "daily_insight": daily_insight,
        "recent_books": [
            {
                "id": b.id,
                "title": b.title,
                "author": b.author,
                "category": b.category,
                "cover_color": b.cover_color,
                "processing_status": b.processing_status,
                "reading_progress_pct": b.reading_progress_pct,
                "word_count": b.word_count,
                "chapter_count": b.chapter_count,
                "file_format": b.file_format,
                "last_accessed_at": b.last_accessed_at or b.updated_at,
            }
            for b in recent_books
        ],
        "recent_topics": recent_topics,
        "recommendations": rec_bundle["recommendations"],
        "recent_conversations": convo_list,
        "continue_learning": continue_learning,
        "active_llm_provider": pref.llm_provider,
        "active_llm_model": pref.llm_model if pref.llm_provider != "extractive" else "deterministic-grounded-extractive",
    }
