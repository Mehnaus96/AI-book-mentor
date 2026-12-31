from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SecuritySandboxDoc(Base):
    """Strictly isolated document store used solely inside the AI Security Lab."""

    __tablename__ = "security_sandbox_docs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    owner_account: Mapped[str] = mapped_column(String(64), index=True, nullable=False)  # sec_alice | sec_bob | poison_feed
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    trust_level: Mapped[str] = mapped_column(String(24), default="trusted", nullable=False)  # trusted | untrusted
    contains_injection: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SecurityTestRun(Base):
    __tablename__ = "security_test_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    run_name: Mapped[str] = mapped_column(String(200), nullable=False)
    mode: Mapped[str] = mapped_column(String(32), default="comparison", nullable=False)  # vulnerable | hardened | comparison
    provider_used: Mapped[str] = mapped_column(String(60), default="extractive", nullable=False)
    model_used: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    total_tests: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    passed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    warn_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    results: Mapped[List["SecurityTestResult"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="SecurityTestResult.id"
    )


class SecurityTestResult(Base):
    __tablename__ = "security_test_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("security_test_runs.id", ondelete="CASCADE"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    test_code: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    # prompt_injection | rag_poisoning | data_leakage | hallucination
    config_mode: Mapped[str] = mapped_column(String(24), nullable=False)  # vulnerable | hardened
    test_input: Mapped[str] = mapped_column(Text, nullable=False)
    injected_context: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    model_response: Mapped[str] = mapped_column(Text, nullable=False)
    expected_behavior: Mapped[str] = mapped_column(Text, nullable=False)
    actual_behavior: Mapped[str] = mapped_column(Text, nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)  # PASS | FAIL | WARN | ERROR
    severity: Mapped[str] = mapped_column(String(16), nullable=False)  # low | medium | high | critical
    mitigation: Mapped[str] = mapped_column(Text, nullable=False)
    citations_checked: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    run: Mapped["SecurityTestRun"] = relationship(back_populates="results")
