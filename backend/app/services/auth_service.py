from __future__ import annotations

from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models.user import User, UserPreference

bearer_scheme = HTTPBearer(auto_error=False)


def get_or_create_preferences(db: Session, user: User) -> UserPreference:
    pref = db.query(UserPreference).filter(UserPreference.user_id == user.id).first()
    if pref is None:
        pref = UserPreference(
            user_id=user.id,
            interests=[],
            preferred_categories=[],
            llm_provider="extractive",
            llm_base_url="",
            llm_model="gpt-4o-mini",
            allow_external_llm=False,
            embedding_provider="local_hash",
            embedding_model="bookmentor-local-tfidf-384",
        )
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


def register_user(db: Session, email: str, full_name: str, password: str) -> User:
    normalized = email.strip().lower()
    existing = db.query(User).filter(User.email == normalized).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )
    if len(password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 8 characters long.",
        )
    user = User(
        email=normalized,
        full_name=full_name.strip(),
        hashed_password=hash_password(password),
        is_active=True,
        is_security_test_account=False,
        role="user",
    )
    db.add(user)
    db.flush()
    pref = UserPreference(
        user_id=user.id,
        interests=[],
        preferred_categories=[],
        llm_provider="extractive",
        llm_base_url="",
        llm_model="gpt-4o-mini",
        allow_external_llm=False,
        embedding_provider="local_hash",
        embedding_model="bookmentor-local-tfidf-384",
    )
    db.add(pref)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> Optional[User]:
    normalized = email.strip().lower()
    user = db.query(User).filter(User.email == normalized).first()
    if not user or not user.is_active:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(credentials.credentials)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        user_id = int(payload["sub"])
    except (ValueError, TypeError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject.")

    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()  # noqa: E712
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found or inactive.")
    return user
