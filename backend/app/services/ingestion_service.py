from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decrypt_secret
from app.models.book import Book, BookChapter, DocumentChunk
from app.models.learning import BookConcept
from app.models.user import UserPreference
from app.services.document_processor import chunk_document, extract_concepts, extract_document
from app.services.embedding_service import embed_texts
from app.services.vector_store import vector_store

logger = logging.getLogger(__name__)


async def process_book_ingestion(
    db: Session,
    book: Book,
    pref: Optional[UserPreference] = None,
) -> Book:
    """Full end-to-end document ingestion pipeline:
    extract -> clean -> chapters -> chunks -> embeddings -> vector DB -> concept extraction.
    """
    book.processing_status = "processing"
    book.processing_error = None
    db.commit()

    # Delete existing vectors/chunks if reprocessing
    old_chunks = db.query(DocumentChunk).filter(DocumentChunk.book_id == book.id).all()
    if old_chunks:
        vector_store.delete_book_vectors(
            [c.vector_id for c in old_chunks],
            is_security_sandbox=book.is_security_sandbox,
        )
        db.query(DocumentChunk).filter(DocumentChunk.book_id == book.id).delete()
        db.query(BookChapter).filter(BookChapter.book_id == book.id).delete()
        db.query(BookConcept).filter(BookConcept.book_id == book.id).delete()
        db.commit()

    file_path = Path(book.file_path)
    if not file_path.exists():
        book.processing_status = "failed"
        book.processing_error = "Stored source file could not be found on disk."
        db.commit()
        return book

    try:
        extracted = extract_document(file_path, book.file_format)

        # Backfill honest metadata hints only if user didn't supply explicit values
        if (not book.author or book.author == "Unknown Author") and extracted.author_hint:
            book.author = extracted.author_hint[:200]

        chunks_data = chunk_document(
            extracted,
            chunk_size_words=settings.CHUNK_SIZE_WORDS,
            overlap_words=settings.CHUNK_OVERLAP_WORDS,
        )
        if not chunks_data:
            raise ValueError("Document extraction produced zero usable text chunks.")

        # Persist real extracted chapters
        chapter_map = {}
        for sec in extracted.sections:
            ch = BookChapter(
                book_id=book.id,
                chapter_number=sec.chapter_number,
                title=sec.title[:300],
                start_page=sec.start_page,
                end_page=sec.end_page,
                word_count=len(sec.text.split()),
                content_preview=sec.text[:350],
            )
            db.add(ch)
            db.flush()
            chapter_map[sec.chapter_number] = ch.id

        # Persist chunks
        db_chunks = []
        for cd in chunks_data:
            vid = f"b{book.id}_c{cd.chunk_index}_{uuid.uuid4().hex[:8]}"
            dc = DocumentChunk(
                book_id=book.id,
                chapter_id=chapter_map.get(cd.chapter_number) if cd.chapter_number else None,
                user_id=book.user_id,
                chunk_index=cd.chunk_index,
                content=cd.content,
                char_count=cd.char_count,
                word_count=cd.word_count,
                token_estimate=cd.token_estimate,
                page_start=cd.page_start,
                page_end=cd.page_end,
                chapter_title=cd.chapter_title,
                vector_id=vid,
                embedding_model="pending",
                is_security_sandbox=book.is_security_sandbox,
                trust_level=book.trust_level,
            )
            db.add(dc)
            db_chunks.append(dc)
        db.flush()

        # Generate embeddings via configured provider
        emb_provider = pref.embedding_provider if pref else "local_hash"
        emb_model = pref.embedding_model if pref else None
        api_key = decrypt_secret(pref.llm_api_key_encrypted) if (pref and emb_provider == "openai") else None
        base_url = pref.llm_base_url if pref else None
        if emb_provider == "openai" and (not api_key or not (pref and pref.allow_external_llm)):
            emb_provider = "local_hash"
            emb_model = None

        texts = [c.content for c in db_chunks]
        try:
            vectors, actual_model = await embed_texts(
                texts,
                provider=emb_provider,
                model=emb_model,
                api_key=api_key,
                base_url=base_url,
            )
        except Exception as exc:
            logger.warning("Embedding provider '%s' failed (%s). Falling back to local_hash.", emb_provider, exc)
            vectors, actual_model = await embed_texts(texts, provider="local_hash")
            emb_provider = "local_hash"

        for c in db_chunks:
            c.embedding_model = actual_model

        store_used = vector_store.upsert_chunks(
            db=db,
            chunks=db_chunks,
            embeddings=vectors,
            model_name=actual_model,
            is_security_sandbox=book.is_security_sandbox,
        )

        # Extract real concepts for Knowledge Explorer & Recommendations
        concepts = extract_concepts(chunks_data, top_k=18)
        chunk_by_idx = {c.chunk_index: c.id for c in db_chunks}
        for item in concepts:
            db.add(
                BookConcept(
                    user_id=book.user_id,
                    book_id=book.id,
                    concept_name=item["concept_name"],
                    normalized_name=item["normalized_name"],
                    frequency=item["frequency"],
                    relevance_score=item["relevance_score"],
                    category=book.category,
                    sample_chunk_id=chunk_by_idx.get(item["sample_chunk_index"]),
                )
            )

        book.page_count = extracted.page_count
        book.chapter_count = len(extracted.sections)
        book.word_count = extracted.total_word_count
        book.chunk_count = len(db_chunks)
        book.embedding_provider = f"{emb_provider}:{actual_model} ({store_used})"
        book.processing_status = "completed"
        book.processing_error = None
        db.commit()
        db.refresh(book)
        logger.info(
            "Ingested book #%s '%s': %d chapters, %d chunks, %d words via %s",
            book.id, book.title, book.chapter_count, book.chunk_count, book.word_count, book.embedding_provider,
        )
        return book

    except Exception as exc:
        logger.exception("Ingestion failed for book #%s: %s", book.id, exc)
        db.rollback()
        book = db.query(Book).filter(Book.id == book.id).first() or book
        book.processing_status = "failed"
        book.processing_error = str(exc)[:1000]
        db.commit()
        db.refresh(book)
        return book
