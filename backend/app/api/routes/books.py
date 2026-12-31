from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import sanitize_filename
from app.db.session import get_db
from app.models.book import Book, DocumentChunk
from app.models.learning import BookConcept
from app.models.user import User
from app.schemas import BookDetailOut, BookOut, BookUpdate
from app.services.activity_service import log_activity
from app.services.auth_service import get_current_user, get_or_create_preferences
from app.services.document_processor import pick_cover_color
from app.services.ingestion_service import process_book_ingestion
from app.services.starter_books import STARTER_BOOKS
from app.services.vector_store import vector_store

router = APIRouter(prefix="/books", tags=["books"])


@router.get("", response_model=List[BookOut])
def list_books(
    search: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    sort_by: str = Query(default="recent"),  # recent | title | author | progress | words
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Book).filter(
        Book.user_id == current_user.id,
        Book.is_security_sandbox == False,  # noqa: E712
    )
    if category and category != "All":
        query = query.filter(Book.category == category)
    if search and search.strip():
        like = f"%{search.strip()}%"
        query = query.filter(
            (Book.title.ilike(like)) | (Book.author.ilike(like)) | (Book.description.ilike(like))
        )

    if sort_by == "title":
        query = query.order_by(Book.title.asc())
    elif sort_by == "author":
        query = query.order_by(Book.author.asc())
    elif sort_by == "progress":
        query = query.order_by(Book.reading_progress_pct.desc())
    elif sort_by == "words":
        query = query.order_by(Book.word_count.desc())
    else:
        query = query.order_by(Book.updated_at.desc())

    return query.all()


@router.get("/categories", response_model=List[str])
def list_categories(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Book.category)
        .filter(Book.user_id == current_user.id, Book.is_security_sandbox == False)  # noqa: E712
        .distinct()
        .all()
    )
    return sorted([r[0] for r in rows if r[0]])


@router.post("/upload", response_model=BookDetailOut, status_code=status.HTTP_201_CREATED)
async def upload_book(
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
    author: Optional[str] = Form(default="Unknown Author"),
    category: Optional[str] = Form(default="General"),
    description: Optional[str] = Form(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file selected.")

    safe_name = sanitize_filename(file.filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{ext}'. Supported formats: PDF, EPUB, TXT, MD.",
        )

    raw_bytes = await file.read()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(raw_bytes) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the {settings.MAX_UPLOAD_SIZE_MB} MB upload limit.",
        )

    user_dir = Path(settings.UPLOAD_DIR) / f"user_{current_user.id}"
    user_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex[:10]}_{safe_name}"
    stored_path = user_dir / stored_name
    stored_path.write_bytes(raw_bytes)

    derived_title = (title or "").strip() or Path(safe_name).stem.replace("_", " ").replace("-", " ").title()
    book = Book(
        user_id=current_user.id,
        title=derived_title[:300],
        author=(author or "Unknown Author").strip()[:200],
        description=(description or "").strip(),
        category=(category or "General").strip()[:100],
        cover_color=pick_cover_color(derived_title),
        file_name=safe_name,
        file_path=str(stored_path),
        file_format=ext.lstrip("."),
        file_size_bytes=len(raw_bytes),
        processing_status="pending",
        is_security_sandbox=False,
        trust_level="trusted",
        last_accessed_at=datetime.now(timezone.utc),
    )
    db.add(book)
    db.commit()
    db.refresh(book)

    pref = get_or_create_preferences(db, current_user)
    book = await process_book_ingestion(db, book, pref)
    log_activity(
        db,
        current_user.id,
        "book_uploaded",
        book_id=book.id,
        topic=book.category,
        metadata={"title": book.title, "format": book.file_format, "status": book.processing_status},
        commit=True,
    )
    return _build_detail(db, book)


@router.post("/import-starter", response_model=List[BookOut])
async def import_starter_books(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explicit opt-in import of 3 real Markdown study guides through the full ingestion pipeline."""
    pref = get_or_create_preferences(db, current_user)
    user_dir = Path(settings.UPLOAD_DIR) / f"user_{current_user.id}"
    user_dir.mkdir(parents=True, exist_ok=True)
    imported: List[Book] = []

    for item in STARTER_BOOKS:
        exists = (
            db.query(Book)
            .filter(
                Book.user_id == current_user.id,
                Book.title == item["title"],
                Book.is_security_sandbox == False,  # noqa: E712
            )
            .first()
        )
        if exists:
            imported.append(exists)
            continue

        stored_path = user_dir / f"starter_{item['filename']}"
        content_bytes = item["content"].encode("utf-8")
        stored_path.write_bytes(content_bytes)

        book = Book(
            user_id=current_user.id,
            title=item["title"],
            author=item["author"],
            description=item["description"],
            category=item["category"],
            cover_color=pick_cover_color(item["title"]),
            file_name=item["filename"],
            file_path=str(stored_path),
            file_format="md",
            file_size_bytes=len(content_bytes),
            processing_status="pending",
            is_security_sandbox=False,
            trust_level="trusted",
            last_accessed_at=datetime.now(timezone.utc),
        )
        db.add(book)
        db.commit()
        db.refresh(book)
        book = await process_book_ingestion(db, book, pref)
        log_activity(db, current_user.id, "book_uploaded", book_id=book.id, topic=book.category, metadata={"starter": True}, commit=True)
        imported.append(book)

    return imported


def _get_owned_book(db: Session, book_id: int, user_id: int) -> Book:
    book = (
        db.query(Book)
        .filter(Book.id == book_id, Book.user_id == user_id, Book.is_security_sandbox == False)  # noqa: E712
        .first()
    )
    if not book:
        raise HTTPException(status_code=404, detail="Book not found in your library.")
    return book


def _build_detail(db: Session, book: Book) -> BookDetailOut:
    from app.schemas import BookConceptOut

    concepts = (
        db.query(BookConcept)
        .filter(BookConcept.book_id == book.id)
        .order_by(BookConcept.relevance_score.desc())
        .all()
    )
    out = BookDetailOut.model_validate(book)
    out.concepts = [BookConceptOut.model_validate(c) for c in concepts]
    return out


@router.get("/{book_id}", response_model=BookDetailOut)
def get_book(book_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    book = _get_owned_book(db, book_id, current_user.id)
    book.last_accessed_at = datetime.now(timezone.utc)
    log_activity(db, current_user.id, "book_opened", book_id=book.id, topic=book.category, commit=False)
    db.commit()
    db.refresh(book)
    return _build_detail(db, book)


@router.patch("/{book_id}", response_model=BookDetailOut)
def update_book(
    book_id: int,
    payload: BookUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    book = _get_owned_book(db, book_id, current_user.id)
    for field in ("title", "author", "description", "category", "reading_progress_pct", "is_read", "is_saved", "user_rating"):
        val = getattr(payload, field)
        if val is not None:
            setattr(book, field, val)
    if payload.is_read is True:
        book.reading_progress_pct = 100.0
    db.commit()
    db.refresh(book)
    return _build_detail(db, book)


@router.post("/{book_id}/reprocess", response_model=BookDetailOut)
async def reprocess_book(
    book_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    book = _get_owned_book(db, book_id, current_user.id)
    pref = get_or_create_preferences(db, current_user)
    book = await process_book_ingestion(db, book, pref)
    return _build_detail(db, book)


@router.delete("/{book_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_book(book_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    book = _get_owned_book(db, book_id, current_user.id)
    vids = [c.vector_id for c in db.query(DocumentChunk).filter(DocumentChunk.book_id == book.id).all()]
    vector_store.delete_book_vectors(vids, is_security_sandbox=False)
    try:
        fp = Path(book.file_path)
        if fp.exists():
            fp.unlink()
    except Exception:
        pass
    db.delete(book)
    db.commit()
    return None
