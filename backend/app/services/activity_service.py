from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.models.recommendation import ActivityEvent


def log_activity(
    db: Session,
    user_id: int,
    event_type: str,
    book_id: Optional[int] = None,
    topic: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    commit: bool = False,
) -> ActivityEvent:
    event = ActivityEvent(
        user_id=user_id,
        event_type=event_type,
        book_id=book_id,
        topic=topic[:200] if topic else None,
        metadata_json=metadata or {},
    )
    db.add(event)
    if commit:
        db.commit()
        db.refresh(event)
    return event
