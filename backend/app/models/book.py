from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Book(Base):
    __tablename__ = "books"
    __table_args__ = (
        Index("ix_books_user_category", "user_id", "category"),
        Index("ix_books_user_sandbox", "user_id", "is_security_sandbox"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)

    title: Mapped[str] = mapped_column(String(300), index=True, nullable=False)
    author: Mapped[str] = mapped_column(String(200), default="Unknown Author", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    category: Mapped[str] = mapped_column(String(100), default="General", index=True, nullable=False)
    cover_color: Mapped[str] = mapped_column(String(24), default="#1e293b", nullable=False)

    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)  # pdf | epub | txt | md
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    page_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # Only when genuinely extracted
    chapter_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    processing_status: Mapped[str] = mapped_column(String(32), default="pending", index=True, nullable=False)
    processing_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    embedding_provider: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)

    reading_progress_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_saved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    user_rating: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Hard isolation flags for AI Security Lab
    is_security_sandbox: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    trust_level: Mapped[str] = mapped_column(String(24), default="trusted", nullable=False)  # trusted | untrusted

    last_accessed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    owner: Mapped["User"] = relationship(back_populates="books")
    chapters: Mapped[List["BookChapter"]] = relationship(
        back_populates="book", cascade="all, delete-orphan", order_by="BookChapter.chapter_number"
    )
    chunks: Mapped[List["DocumentChunk"]] = relationship(
        back_populates="book", cascade="all, delete-orphan", order_by="DocumentChunk.chunk_index"
    )
    concepts: Mapped[List["BookConcept"]] = relationship(back_populates="book", cascade="all, delete-orphan")


class BookChapter(Base):
    __tablename__ = "book_chapters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True, nullable=False)
    chapter_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    start_page: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    end_page: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    word_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    content_preview: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    book: Mapped["Book"] = relationship(back_populates="chapters")
    chunks: Mapped[List["DocumentChunk"]] = relationship(back_populates="chapter")


class DocumentChunk(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        Index("ix_chunks_user_book", "user_id", "book_id"),
        Index("ix_chunks_sandbox_trust", "is_security_sandbox", "trust_level"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True, nullable=False)
    chapter_id: Mapped[Optional[int]] = mapped_column(ForeignKey("book_chapters.id", ondelete="SET NULL"), nullable=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)

    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)
    token_estimate: Mapped[int] = mapped_column(Integer, nullable=False)

    # Strictly nullable — never fabricated
    page_start: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    page_end: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    chapter_title: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)

    vector_id: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(120), nullable=False)
    is_security_sandbox: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    trust_level: Mapped[str] = mapped_column(String(24), default="trusted", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    book: Mapped["Book"] = relationship(back_populates="chunks")
    chapter: Mapped[Optional["BookChapter"]] = relationship(back_populates="chunks")
    embedding_meta: Mapped[Optional["EmbeddingMeta"]] = relationship(
        back_populates="chunk", uselist=False, cascade="all, delete-orphan"
    )


class EmbeddingMeta(Base):
    __tablename__ = "embeddings_meta"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chunk_id: Mapped[int] = mapped_column(ForeignKey("document_chunks.id", ondelete="CASCADE"), unique=True, nullable=False)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    vector_store: Mapped[str] = mapped_column(String(40), nullable=False)  # chromadb | sqlite_vector
    collection_name: Mapped[str] = mapped_column(String(120), nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    vector_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # Compact fallback when native Chroma wheel unavailable
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    chunk: Mapped["DocumentChunk"] = relationship(back_populates="embedding_meta")
