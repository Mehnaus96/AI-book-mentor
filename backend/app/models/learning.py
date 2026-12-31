from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Summary(Base):
    __tablename__ = "summaries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True, nullable=False)
    chapter_id: Mapped[Optional[int]] = mapped_column(ForeignKey("book_chapters.id", ondelete="SET NULL"), nullable=True)

    summary_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    # short | detailed | chapter | takeaways | arguments | lessons | quotations | flashcards
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    content_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    structured_data: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    source_citations: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    provider_used: Mapped[str] = mapped_column(String(60), default="extractive", nullable=False)
    model_used: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    is_extractive_mode: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class LearningSession(Base):
    __tablename__ = "learning_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True, nullable=False)

    topic: Mapped[str] = mapped_column(String(240), index=True, nullable=False)
    difficulty: Mapped[str] = mapped_column(String(24), default="beginner", nullable=False)  # beginner | intermediate | advanced
    current_stage: Mapped[int] = mapped_column(Integer, default=1, nullable=False)  # 1..5
    status: Mapped[str] = mapped_column(String(24), default="in_progress", index=True, nullable=False)
    stage_contents: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    user_feedback: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    quiz_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="learning_sessions")
    quiz_attempts: Mapped[List["QuizAttempt"]] = relationship(back_populates="session", cascade="all, delete-orphan")


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    session_id: Mapped[int] = mapped_column(ForeignKey("learning_sessions.id", ondelete="CASCADE"), index=True, nullable=False)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True, nullable=False)

    topic: Mapped[str] = mapped_column(String(240), nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    user_answer: Mapped[str] = mapped_column(Text, nullable=False)
    expected_key_points: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)  # 0..100
    feedback: Mapped[str] = mapped_column(Text, default="", nullable=False)
    difficulty: Mapped[str] = mapped_column(String(24), default="beginner", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    session: Mapped["LearningSession"] = relationship(back_populates="quiz_attempts")


class BookConcept(Base):
    __tablename__ = "book_concepts"
    __table_args__ = (
        Index("ix_concepts_user_norm", "user_id", "normalized_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True, nullable=False)
    concept_name: Mapped[str] = mapped_column(String(140), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(140), index=True, nullable=False)
    frequency: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    relevance_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    category: Mapped[str] = mapped_column(String(100), default="General", nullable=False)
    sample_chunk_id: Mapped[Optional[int]] = mapped_column(ForeignKey("document_chunks.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    book: Mapped["Book"] = relationship(back_populates="concepts")
