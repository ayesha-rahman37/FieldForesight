import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, Response
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.role import Role
from app.models.session import UserSession
from app.models.user import User

security = HTTPBearer()
security_optional = HTTPBearer(auto_error=False)

SESSION_COOKIE_NAME = "session_token"
SESSION_TTL_HOURS = 24


def _utcnow_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def hash_session_token(raw_token: str) -> str:
    """Sessions store only the SHA-256 hash of the raw token, never raw."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_session(db: Session, user_id: int) -> str:
    """Create a session row with the hashed token; return the RAW token.

    The raw token is returned once (for the cookie / response body);
    only its SHA-256 hash is persisted. Caller commits.
    """
    raw_token = secrets.token_urlsafe(32)
    db.add(UserSession(
        user_id=user_id,
        session_token=hash_session_token(raw_token),
        expires_at=_utcnow_naive() + timedelta(hours=SESSION_TTL_HOURS),
    ))
    db.flush()
    return raw_token


def _cookie_secure() -> bool:
    return os.getenv("COOKIE_SECURE", "true").strip().lower() not in ("0", "false", "no", "off")


def set_session_cookie(response: Response, raw_token: str) -> None:
    """httpOnly, Secure, SameSite=Lax session cookie (24h)."""
    response.set_cookie(
        SESSION_COOKIE_NAME,
        raw_token,
        max_age=SESSION_TTL_HOURS * 3600,
        path="/",
        httponly=True,
        secure=_cookie_secure(),
        samesite="lax",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        SESSION_COOKIE_NAME, path="/", httponly=True,
        secure=_cookie_secure(), samesite="lax",
    )


def _resolve_raw_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
) -> str | None:
    """Cookie first (browser), then Bearer (API clients during transition)."""
    cookie = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie:
        return cookie
    if credentials:
        return credentials.credentials
    return None


def _user_for_token(db: Session, raw_token: str) -> User | None:
    session = (
        db.query(UserSession)
        .filter(UserSession.session_token == hash_session_token(raw_token))
        .first()
    )
    if not session:
        return None
    if session.expires_at < _utcnow_naive():
        db.delete(session)
        db.commit()
        return None
    return db.query(User).filter(User.id == session.user_id).first()


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(security_optional),
    db: Session = Depends(get_db),
) -> User:
    raw_token = _resolve_raw_token(request, credentials)
    if not raw_token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user = _user_for_token(db, raw_token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired session")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="User account is inactive")
    return user


def get_optional_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(security_optional),
    db: Session = Depends(get_db),
) -> User | None:
    raw_token = _resolve_raw_token(request, credentials)
    if not raw_token:
        return None
    user = _user_for_token(db, raw_token)
    if not user or not user.is_active:
        return None
    return user


def get_current_admin(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    role = db.query(Role).filter(Role.id == current_user.role_id).first()
    if not role or role.name != "admin":
        raise HTTPException(
            status_code=403,
            detail="Admin access required",
        )
    return current_user
