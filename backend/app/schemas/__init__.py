from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    role: str
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class PreferencesOut(BaseModel):
    interests: List[str]
    preferred_categories: List[str]
    llm_provider: str
    llm_base_url: str
    llm_model: str
    has_api_key: bool
    allow_external_llm: bool
    embedding_provider: str
    embedding_model: str
    reading_goal_minutes: int
    theme_density: str


class PreferencesUpdate(BaseModel):
    interests: Optional[List[str]] = None
    preferred_categories: Optional[List[str]] = None
    llm_provider: Optional[str] = None
    llm_base_url: Optional[str] = None
    llm_model: Optional[str] = None
    llm_api_key: Optional[str] = None  # Never echoed back
    clear_api_key: Optional[bool] = False
    allow_external_llm: Optional[bool] = None
    embedding_provider: Optional[str] = None
    embedding_model: Optional[str] = None
    reading_goal_minutes: Optional[int] = Field(default=None, ge=5, le=480)
    theme_density: Optional[str] = None


class BookUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    author: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    reading_progress_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    is_read: Optional[bool] = None
    is_saved: Optional[bool] = None
    user_rating: Optional[int] = Field(default=None, ge=1, le=5)


class BookChapterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    chapter_number: int
    title: str
    start_page: Optional[int]
    end_page: Optional[int]
    word_count: int
    content_preview: str


class BookOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    author: str
    description: str
    category: str
    cover_color: str
    file_name: str
    file_format: str
    file_size_bytes: int
    page_count: Optional[int]
    chapter_count: int
    word_count: int
    chunk_count: int
    processing_status: str
    processing_error: Optional[str]
    embedding_provider: Optional[str]
    reading_progress_pct: float
    is_read: bool
    is_saved: bool
    user_rating: Optional[int]
    last_accessed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class BookConceptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    concept_name: str
    frequency: int
    relevance_score: float


class BookDetailOut(BookOut):
    chapters: List[BookChapterOut] = []
    concepts: List[BookConceptOut] = []


class ConversationCreate(BaseModel):
    title: Optional[str] = "New Conversation"
    scope_mode: str = "library"  # single | multi | library
    selected_book_ids: List[int] = []


class ConversationUpdate(BaseModel):
    title: Optional[str] = None
    scope_mode: Optional[str] = None
    selected_book_ids: Optional[List[int]] = None


class ChatMessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    scope_mode: Optional[str] = None
    selected_book_ids: Optional[List[int]] = None


class TeachSessionCreate(BaseModel):
    book_id: int
    topic: str = Field(min_length=2, max_length=240)
    difficulty: str = "beginner"  # beginner | intermediate | advanced


class TeachAdvanceRequest(BaseModel):
    stage: int = Field(ge=1, le=5)
    difficulty: Optional[str] = None
    feedback: Optional[str] = None


class QuizSubmitRequest(BaseModel):
    user_answer: str = Field(min_length=1, max_length=4000)


class SummaryGenerateRequest(BaseModel):
    book_id: int
    summary_type: str  # short | detailed | chapter | takeaways | arguments | lessons | quotations | flashcards
    chapter_id: Optional[int] = None


class RecommendationFeedbackRequest(BaseModel):
    candidate_key: str
    book_id: Optional[int] = None
    feedback_type: str  # like | dislike | save | mark_read | rate
    rating: Optional[int] = Field(default=None, ge=1, le=5)


class CompareRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=200)
    book_ids: List[int] = Field(min_length=2)


class SecurityRunRequest(BaseModel):
    mode: str = "comparison"  # vulnerable | hardened | comparison
    run_name: Optional[str] = None
    custom_injection_prompt: Optional[str] = None
    custom_hallucination_query: Optional[str] = None


class SecurityDocCreate(BaseModel):
    owner_account: str = "poison_feed"
    title: str = Field(min_length=2, max_length=240)
    content: str = Field(min_length=10, max_length=10000)
    trust_level: str = "untrusted"
    contains_injection: bool = False
