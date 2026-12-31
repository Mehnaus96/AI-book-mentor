from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_security_test_account: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="user", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    preferences: Mapped[Optional["UserPreference"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    books: Mapped[List["Book"]] = relationship(back_populates="owner", cascade="all, delete-orphan")
    conversations: Mapped[List["Conversation"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    learning_sessions: Mapped[List["LearningSession"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class UserPreference(Base):
    __tablename__ = "user_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False)
    interests: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    preferred_categories: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    # AI Provider Configuration
    llm_provider: Mapped[str] = mapped_column(String(40), default="extractive", nullable=False)  # openai | ollama | extractive
    llm_base_url: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    llm_model: Mapped[str] = mapped_column(String(120), default="gpt-4o-mini", nullable=False)
    llm_api_key_encrypted: Mapped[str] = mapped_column(Text, default="", nullable=False)
    allow_external_llm: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    embedding_provider: Mapped[str] = mapped_column(String(40), default="local_hash", nullable=False)  # local_hash | openai | ollama
    embedding_model: Mapped[str] = mapped_column(String(120), default="bookmentor-local-tfidf-384", nullable=False)

    reading_goal_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    theme_density: Mapped[str] = mapped_column(String(32), default="comfortable", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="preferences")
