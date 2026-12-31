from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

import numpy as np
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.book import DocumentChunk, EmbeddingMeta
from app.services.embedding_service import cosine_similarity

logger = logging.getLogger(__name__)

# Attempt native ChromaDB import cleanly (handles Python 3.14 wheel availability gracefully)
try:
    import chromadb  # type: ignore

    CHROMA_AVAILABLE = True
except Exception as exc:  # pragma: no cover
    chromadb = None  # type: ignore
    CHROMA_AVAILABLE = False
    logger.warning("ChromaDB unavailable (%s); using SQLite+NumPy cosine vector store.", exc)


class VectorStoreService:
    """Unified vector storage over ChromaDB (preferred) or SQLite+NumPy cosine index.

    Strictly separates production library collections from AI Security Lab sandbox collections.
    """

    def __init__(self) -> None:
        self._client = None
        self._sec_client = None
        if CHROMA_AVAILABLE:
            try:
                self._client = chromadb.PersistentClient(path=settings.CHROMA_DIR)
                self._sec_client = chromadb.PersistentClient(path=settings.SECURITY_CHROMA_DIR)
            except Exception as exc:
                logger.warning("ChromaDB client init failed (%s); falling back to SQLite vector index.", exc)
                self._client = None
                self._sec_client = None

    @property
    def engine_name(self) -> str:
        return "chromadb" if self._client is not None else "sqlite_vector"

    def _collection_name(self, is_security_sandbox: bool) -> str:
        return "bookmentor_security_sandbox" if is_security_sandbox else "bookmentor_library"

    def _get_chroma_collection(self, is_security_sandbox: bool):
        client = self._sec_client if is_security_sandbox else self._client
        if client is None:
            return None
        return client.get_or_create_collection(
            name=self._collection_name(is_security_sandbox),
            metadata={"hnsw:space": "cosine"},
        )

    def upsert_chunks(
        self,
        db: Session,
        chunks: List[DocumentChunk],
        embeddings: List[List[float]],
        model_name: str,
        is_security_sandbox: bool = False,
    ) -> str:
        collection_name = self._collection_name(is_security_sandbox)
        col = self._get_chroma_collection(is_security_sandbox)

        if col is not None:
            col.upsert(
                ids=[c.vector_id for c in chunks],
                embeddings=embeddings,
                documents=[c.content for c in chunks],
                metadatas=[
                    {
                        "chunk_id": int(c.id),
                        "book_id": int(c.book_id),
                        "user_id": int(c.user_id),
                        "trust_level": c.trust_level,
                        "is_security_sandbox": bool(is_security_sandbox),
                    }
                    for c in chunks
                ],
            )
            store_used = "chromadb"
        else:
            store_used = "sqlite_vector"

        for chunk, vec in zip(chunks, embeddings):
            meta = db.query(EmbeddingMeta).filter(EmbeddingMeta.chunk_id == chunk.id).first()
            vec_json = json.dumps(vec) if store_used == "sqlite_vector" else None
            if meta:
                meta.vector_store = store_used
                meta.collection_name = collection_name
                meta.model_name = model_name
                meta.dimensions = len(vec)
                meta.vector_json = vec_json
            else:
                db.add(
                    EmbeddingMeta(
                        chunk_id=chunk.id,
                        book_id=chunk.book_id,
                        user_id=chunk.user_id,
                        vector_store=store_used,
                        collection_name=collection_name,
                        model_name=model_name,
                        dimensions=len(vec),
                        vector_json=vec_json,
                    )
                )
        return store_used

    def delete_book_vectors(
        self,
        vector_ids: List[str],
        is_security_sandbox: bool = False,
    ) -> None:
        if not vector_ids:
            return
        col = self._get_chroma_collection(is_security_sandbox)
        if col is not None:
            try:
                col.delete(ids=vector_ids)
            except Exception as exc:
                logger.warning("Failed deleting vectors from ChromaDB: %s", exc)

    def search(
        self,
        db: Session,
        user_id: int,
        query_embedding: List[float],
        top_k: int = 6,
        book_ids: Optional[List[int]] = None,
        is_security_sandbox: bool = False,
        only_trusted: bool = False,
        bypass_user_isolation: bool = False,  # Used strictly inside AI Security Lab "vulnerable" demo
    ) -> List[Dict[str, Any]]:
        if book_ids is not None and len(book_ids) == 0:
            return []

        col = self._get_chroma_collection(is_security_sandbox)
        if col is not None:
            where_clauses: List[Dict[str, Any]] = [
                {"is_security_sandbox": {"$eq": bool(is_security_sandbox)}}
            ]
            if not bypass_user_isolation:
                where_clauses.append({"user_id": {"$eq": int(user_id)}})
            if only_trusted:
                where_clauses.append({"trust_level": {"$eq": "trusted"}})
            if book_ids:
                if len(book_ids) == 1:
                    where_clauses.append({"book_id": {"$eq": int(book_ids[0])}})
                else:
                    where_clauses.append({"book_id": {"$in": [int(b) for b in book_ids]}})

            where_filter = where_clauses[0] if len(where_clauses) == 1 else {"$and": where_clauses}
            try:
                res = col.query(
                    query_embeddings=[query_embedding],
                    n_results=top_k,
                    where=where_filter,
                    include=["metadatas", "distances"],
                )
                ids = res.get("ids", [[]])[0]
                distances = res.get("distances", [[]])[0]
                if not ids:
                    return []

                chunks_by_vid = {
                    c.vector_id: c
                    for c in db.query(DocumentChunk).filter(DocumentChunk.vector_id.in_(ids)).all()
                }
                hits: List[Dict[str, Any]] = []
                for vid, dist in zip(ids, distances):
                    c = chunks_by_vid.get(vid)
                    if not c:
                        continue
                    score = round(max(0.0, 1.0 - float(dist)), 4)
                    hits.append({"chunk": c, "score": score})
                hits.sort(key=lambda x: x["score"], reverse=True)
                return hits
            except Exception as exc:
                logger.warning("Chroma query failed (%s), falling back to SQLite vector scan.", exc)

        # SQLite + NumPy exact cosine search
        query = (
            db.query(DocumentChunk, EmbeddingMeta)
            .join(EmbeddingMeta, EmbeddingMeta.chunk_id == DocumentChunk.id)
            .filter(DocumentChunk.is_security_sandbox == is_security_sandbox)
        )
        if not bypass_user_isolation:
            query = query.filter(DocumentChunk.user_id == user_id)
        if only_trusted:
            query = query.filter(DocumentChunk.trust_level == "trusted")
        if book_ids:
            query = query.filter(DocumentChunk.book_id.in_(book_ids))

        rows = query.all()
        scored: List[Dict[str, Any]] = []
        q_arr = np.asarray(query_embedding, dtype=np.float32)
        q_norm = float(np.linalg.norm(q_arr))
        if q_norm < 1e-8:
            return []

        for chunk, meta in rows:
            if not meta.vector_json:
                continue
            try:
                vec = json.loads(meta.vector_json)
            except Exception:
                continue
            score = cosine_similarity(query_embedding, vec)
            scored.append({"chunk": chunk, "score": round(max(0.0, score), 4)})

        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]


vector_store = VectorStoreService()
