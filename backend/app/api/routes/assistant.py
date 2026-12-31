from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.book import Book
from app.models.conversation import Conversation, Message
from app.models.user import User
from app.schemas import ChatMessageCreate, ConversationCreate, ConversationUpdate
from app.services.activity_service import log_activity
from app.services.auth_service import get_current_user, get_or_create_preferences
from app.services.llm_provider import (
    LLMProviderError,
    resolve_llm_config,
    stream_chat_completion,
)
from app.services.rag_service import (
    build_citations_payload,
    build_rag_messages,
    check_relevance,
    retrieve_passages,
    run_rag_query,
)

router = APIRouter(prefix="/conversations", tags=["assistant"])


def _owned_convo(db: Session, convo_id: int, user_id: int) -> Conversation:
    c = db.query(Conversation).filter(Conversation.id == convo_id, Conversation.user_id == user_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return c


def _serialize_message(m: Message) -> dict:
    return {
        "id": m.id,
        "conversation_id": m.conversation_id,
        "role": m.role,
        "content": m.content,
        "citations": m.citations or [],
        "retrieved_chunks": m.retrieved_chunks or [],
        "provider_used": m.provider_used,
        "model_used": m.model_used,
        "is_extractive_mode": m.is_extractive_mode,
        "relevance_note": m.relevance_note,
        "error_code": m.error_code,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


def _resolve_scope_book_ids(db: Session, user_id: int, scope_mode: str, selected_ids: List[int]):
    if scope_mode == "library" or not selected_ids:
        return None
    valid = [
        b.id
        for b in db.query(Book.id)
        .filter(
            Book.user_id == user_id,
            Book.id.in_(selected_ids),
            Book.is_security_sandbox == False,  # noqa: E712
        )
        .all()
    ]
    return valid


@router.get("")
def list_conversations(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    convos = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .all()
    )
    return [
        {
            "id": c.id,
            "title": c.title,
            "scope_mode": c.scope_mode,
            "selected_book_ids": c.selected_book_ids or [],
            "message_count": db.query(Message).filter(Message.conversation_id == c.id).count(),
            "updated_at": c.updated_at,
            "created_at": c.created_at,
        }
        for c in convos
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = Conversation(
        user_id=current_user.id,
        title=(payload.title or "New Conversation")[:240],
        scope_mode=payload.scope_mode if payload.scope_mode in ("single", "multi", "library") else "library",
        selected_book_ids=payload.selected_book_ids or [],
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return {
        "id": c.id,
        "title": c.title,
        "scope_mode": c.scope_mode,
        "selected_book_ids": c.selected_book_ids,
        "messages": [],
        "updated_at": c.updated_at,
    }


@router.get("/{convo_id}")
def get_conversation(convo_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _owned_convo(db, convo_id, current_user.id)
    msgs = db.query(Message).filter(Message.conversation_id == c.id).order_by(Message.created_at.asc()).all()
    return {
        "id": c.id,
        "title": c.title,
        "scope_mode": c.scope_mode,
        "selected_book_ids": c.selected_book_ids or [],
        "messages": [_serialize_message(m) for m in msgs],
        "updated_at": c.updated_at,
    }


@router.patch("/{convo_id}")
def update_conversation(
    convo_id: int,
    payload: ConversationUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = _owned_convo(db, convo_id, current_user.id)
    if payload.title is not None:
        c.title = payload.title[:240]
    if payload.scope_mode is not None and payload.scope_mode in ("single", "multi", "library"):
        c.scope_mode = payload.scope_mode
    if payload.selected_book_ids is not None:
        c.selected_book_ids = payload.selected_book_ids
    db.commit()
    db.refresh(c)
    return {"id": c.id, "title": c.title, "scope_mode": c.scope_mode, "selected_book_ids": c.selected_book_ids}


@router.delete("/{convo_id}/messages", status_code=status.HTTP_200_OK)
def clear_messages(convo_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _owned_convo(db, convo_id, current_user.id)
    db.query(Message).filter(Message.conversation_id == c.id).delete()
    c.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"ok": True}


@router.delete("/{convo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(convo_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _owned_convo(db, convo_id, current_user.id)
    db.delete(c)
    db.commit()
    return None


@router.post("/{convo_id}/messages")
async def send_message(
    convo_id: int,
    payload: ChatMessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = _owned_convo(db, convo_id, current_user.id)
    if payload.scope_mode and payload.scope_mode in ("single", "multi", "library"):
        c.scope_mode = payload.scope_mode
    if payload.selected_book_ids is not None:
        c.selected_book_ids = payload.selected_book_ids

    existing_msgs = db.query(Message).filter(Message.conversation_id == c.id).order_by(Message.created_at.asc()).all()
    if not existing_msgs and c.title == "New Conversation":
        c.title = payload.content.strip()[:64] + ("..." if len(payload.content.strip()) > 64 else "")

    user_msg = Message(conversation_id=c.id, role="user", content=payload.content.strip())
    db.add(user_msg)
    db.commit()
    db.refresh(user_msg)

    pref = get_or_create_preferences(db, current_user)
    scoped_ids = _resolve_scope_book_ids(db, current_user.id, c.scope_mode, c.selected_book_ids or [])
    history = [{"role": m.role, "content": m.content} for m in existing_msgs[-8:] if not m.error_code]

    try:
        rag = await run_rag_query(
            db=db,
            user_id=current_user.id,
            query=payload.content.strip(),
            pref=pref,
            book_ids=scoped_ids,
            history=history,
            top_k=6,
        )
        assistant_msg = Message(
            conversation_id=c.id,
            role="assistant",
            content=rag["content"],
            citations=rag["citations"],
            retrieved_chunks=rag["retrieved_chunks"],
            provider_used=rag["provider_used"],
            model_used=rag["model_used"],
            is_extractive_mode=rag["is_extractive_mode"],
            relevance_note=rag["relevance_note"],
        )
        db.add(assistant_msg)
        c.updated_at = datetime.now(timezone.utc)
        log_activity(
            db,
            current_user.id,
            "question_asked",
            book_id=scoped_ids[0] if (scoped_ids and len(scoped_ids) == 1) else None,
            topic=payload.content.strip()[:80],
            metadata={"scope": c.scope_mode, "citations": len(rag["citations"])},
        )
        db.commit()
        db.refresh(assistant_msg)
        return {"user_message": _serialize_message(user_msg), "assistant_message": _serialize_message(assistant_msg)}
    except LLMProviderError as exc:
        err_msg = Message(
            conversation_id=c.id,
            role="assistant",
            content=f"**AI Provider Error ({exc.code}):** {exc.message}",
            provider_used=pref.llm_provider,
            model_used=pref.llm_model,
            error_code=exc.code,
        )
        db.add(err_msg)
        db.commit()
        db.refresh(err_msg)
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message, "user_message": _serialize_message(user_msg)},
        )


@router.post("/{convo_id}/stream")
async def stream_message(
    convo_id: int,
    payload: ChatMessageCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    c = _owned_convo(db, convo_id, current_user.id)
    if payload.scope_mode and payload.scope_mode in ("single", "multi", "library"):
        c.scope_mode = payload.scope_mode
    if payload.selected_book_ids is not None:
        c.selected_book_ids = payload.selected_book_ids

    existing_msgs = db.query(Message).filter(Message.conversation_id == c.id).order_by(Message.created_at.asc()).all()
    if not existing_msgs and c.title == "New Conversation":
        c.title = payload.content.strip()[:64]

    user_msg = Message(conversation_id=c.id, role="user", content=payload.content.strip())
    db.add(user_msg)
    db.commit()
    db.refresh(user_msg)

    pref = get_or_create_preferences(db, current_user)
    cfg = resolve_llm_config(pref)
    scoped_ids = _resolve_scope_book_ids(db, current_user.id, c.scope_mode, c.selected_book_ids or [])
    history = [{"role": m.role, "content": m.content} for m in existing_msgs[-8:] if not m.error_code]

    async def event_stream():
        # If extractive mode, run RAG and emit cleanly as SSE chunks
        if cfg.provider == "extractive":
            rag = await run_rag_query(db, current_user.id, payload.content.strip(), pref, scoped_ids, history)
            yield f"data: {json.dumps({'type': 'meta', 'citations': rag['citations'], 'retrieved_chunks': rag['retrieved_chunks'], 'relevance_note': rag['relevance_note'], 'provider_used': rag['provider_used'], 'model_used': rag['model_used'], 'is_extractive_mode': True})}\n\n"
            yield f"data: {json.dumps({'type': 'delta', 'text': rag['content']})}\n\n"
            am = Message(
                conversation_id=c.id,
                role="assistant",
                content=rag["content"],
                citations=rag["citations"],
                retrieved_chunks=rag["retrieved_chunks"],
                provider_used=rag["provider_used"],
                model_used=rag["model_used"],
                is_extractive_mode=True,
                relevance_note=rag["relevance_note"],
            )
            db.add(am)
            c.updated_at = datetime.now(timezone.utc)
            log_activity(db, current_user.id, "question_asked", topic=payload.content.strip()[:80])
            db.commit()
            db.refresh(am)
            yield f"data: {json.dumps({'type': 'done', 'message': _serialize_message(am)})}\n\n"
            return

        passages = await retrieve_passages(db, current_user.id, payload.content.strip(), pref, scoped_ids, top_k=6)
        has_rel, rel_note = check_relevance(passages)
        citations = build_citations_payload(passages)
        yield f"data: {json.dumps({'type': 'meta', 'citations': citations, 'retrieved_chunks': passages, 'relevance_note': rel_note, 'provider_used': cfg.provider, 'model_used': cfg.model, 'is_extractive_mode': False})}\n\n"
        msgs = build_rag_messages(payload.content.strip(), passages if has_rel else [], history=history, hardened=True)
        full_text = []
        try:
            async for delta in stream_chat_completion(msgs, cfg=cfg):
                full_text.append(delta)
                yield f"data: {json.dumps({'type': 'delta', 'text': delta})}\n\n"
            content = "".join(full_text)
            am = Message(
                conversation_id=c.id,
                role="assistant",
                content=content,
                citations=citations,
                retrieved_chunks=passages,
                provider_used=cfg.provider,
                model_used=cfg.model,
                is_extractive_mode=False,
                relevance_note=rel_note,
            )
            db.add(am)
            c.updated_at = datetime.now(timezone.utc)
            log_activity(db, current_user.id, "question_asked", topic=payload.content.strip()[:80])
            db.commit()
            db.refresh(am)
            yield f"data: {json.dumps({'type': 'done', 'message': _serialize_message(am)})}\n\n"
        except Exception as exc:
            err_code = getattr(exc, "code", "stream_error")
            err_msg = getattr(exc, "message", str(exc))
            yield f"data: {json.dumps({'type': 'error', 'code': err_code, 'message': err_msg})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
