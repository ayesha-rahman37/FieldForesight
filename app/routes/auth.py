from sqlalchemy import func
import os
from datetime import datetime, timedelta, timezone
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.data.district_coordinates import normalize_region_name
from app.database import get_db
from app.models.role import Role
from app.models.session import UserSession
from app.models.user import User
from app.models.user_preference import UserPreference
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    GoogleOAuthRequest,
    TokenResponse,
    UserResponse,
)
from app.services.auth_service import (
    SESSION_COOKIE_NAME,
    clear_session_cookie,
    create_session,
    get_current_user,
    hash_session_token,
    security_optional,
    set_session_cookie,
)
from app.services.security import hash_password, verify_password
from app.services.email_validator import validate_email_address

router = APIRouter()


def _utcnow_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


@router.post("/register", response_model=TokenResponse)
def register_user(data: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    lang = request.headers.get("Accept-Language", "en")
    is_valid, err_msg = validate_email_address(data.email, language=lang)
    if not is_valid:
        raise HTTPException(status_code=400, detail=err_msg)

    existing_user = (
        db.query(User)
        .filter((User.username == data.username) | (User.email == data.email))
        .first()
    )

    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="Username or email already registered",
        )

    try:
        farmer_role = db.query(Role).filter(Role.name == "farmer").first()
        if not farmer_role:
            farmer_role = Role(name="farmer")
            admin_role = Role(name="admin")
            db.add_all([admin_role, farmer_role])
            db.flush()

        new_user = User(
            username=data.username,
            email=data.email,
            password_hash=hash_password(data.password),
            role_id=farmer_role.id,
            is_active=True,
        )
        db.add(new_user)
        db.flush()

        if data.region:
            pref = UserPreference(
                user_id=new_user.id,
                last_crop="Rice",
                last_region=normalize_region_name(data.region),
            )
            db.add(pref)

        session_token = create_session(db, new_user.id)
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Registration failed") from exc

    set_session_cookie(response, session_token)
    return {"token_type": "cookie"}


@router.post("/login", response_model=TokenResponse)
def login_user(data: LoginRequest, response: Response, db: Session = Depends(get_db)):
    identity = data.username.strip()
    user = db.query(User).filter(User.username == identity).first()
    if user is None and identity:
        folded = identity.lower()
        candidates = db.query(User).filter((func.lower(User.email) == folded) | (func.lower(User.username) == folded)).limit(2).all()
        user = candidates[0] if len(candidates) == 1 else None

    if not user or user.password_hash == "oauth_managed_google" or not verify_password(data.password, user.password_hash):
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=403,
            detail="User account is inactive",
        )

    session_token = create_session(db, user.id)
    db.commit()

    set_session_cookie(response, session_token)
    return {"token_type": "cookie"}


@router.post("/oauth/google", response_model=TokenResponse)
def google_oauth_login(data: GoogleOAuthRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """
    Verifies a Google ID token with the official Google library ONLY.

    - Missing GOOGLE_CLIENT_ID -> 500 (audience is never None).
    - Any verification exception -> 401. There is NO unverified-payload
      fallback: email/sub from an unverified token are never trusted.
    - Claims are re-checked (iss/aud/exp/sub/email); email_verified is
      intentionally not required.
    - User lookup: google_sub first; email match with empty google_sub
      links the account; email match with a DIFFERENT google_sub -> 409.
    """
    google_client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    if not google_client_id:
        raise HTTPException(status_code=500, detail="Google auth not configured")

    try:
        from google.oauth2 import id_token
        from google.auth.transport import requests as google_requests

        id_info = id_token.verify_oauth2_token(
            data.credential.strip(),
            google_requests.Request(),
            google_client_id,
        )
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid Google token")

    iss = id_info.get("iss")
    aud = id_info.get("aud")
    exp = id_info.get("exp")
    sub = id_info.get("sub")
    email = id_info.get("email")
    name = id_info.get("name") or id_info.get("given_name")

    if iss not in ("accounts.google.com", "https://accounts.google.com"):
        raise HTTPException(status_code=401, detail="Invalid Google token issuer")
    if aud != google_client_id:
        raise HTTPException(status_code=401, detail="Invalid Google token audience")
    if not exp or float(exp) < datetime.now(timezone.utc).timestamp():
        raise HTTPException(status_code=401, detail="Google token expired")
    if not sub or not email:
        raise HTTPException(status_code=401, detail="Google token missing required claims")

    lang = request.headers.get("Accept-Language", "en")
    is_valid, err_msg = validate_email_address(email, language=lang)
    if not is_valid:
        raise HTTPException(status_code=400, detail=err_msg)

    # Lookup by google_sub first; then email (link or conflict).
    user = db.query(User).filter(User.google_sub == sub).first()
    if user is None:
        by_email = db.query(User).filter(User.email == email).first()
        if by_email is not None:
            if by_email.google_sub:
                raise HTTPException(status_code=409, detail="Account already linked to a different Google account")
            by_email.google_sub = sub
            user = by_email
            db.commit()
    if user is None:
        farmer_role = db.query(Role).filter(Role.name == "farmer").first()
        if not farmer_role:
            farmer_role = Role(name="farmer")
            db.add(farmer_role)
            db.flush()

        base_username = email.split("@")[0]
        existing_username = db.query(User).filter(User.username == base_username).first()
        username = base_username if not existing_username else f"{base_username}_{secrets.token_hex(2)}"

        user = User(
            username=username,
            email=email,
            google_sub=sub,
            password_hash="oauth_managed_google",
            role_id=farmer_role.id,
            is_active=True,
        )
        db.add(user)
        db.flush()

        pref = UserPreference(
            user_id=user.id,
            last_crop="Rice",
            last_region="Dhaka",
        )
        db.add(pref)
        db.commit()

    if not user.is_active:
        raise HTTPException(
            status_code=403,
            detail="User account is inactive",
        )

    session_token = create_session(db, user.id)
    db.commit()

    set_session_cookie(response, session_token)
    return {"token_type": "cookie"}


@router.get("/me", response_model=UserResponse)
def get_my_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    role_obj = db.query(Role).filter(Role.id == current_user.role_id).first()
    role_name = role_obj.name if role_obj else "farmer"

    return {
        "id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "role_id": current_user.role_id,
        "role": role_name,
        "is_active": current_user.is_active,
    }


@router.post("/logout")
def logout_user(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(security_optional),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw_token = request.cookies.get(SESSION_COOKIE_NAME) or (credentials.credentials if credentials else None)
    if raw_token:
        (
            db.query(UserSession)
            .filter(
                UserSession.user_id == current_user.id,
                UserSession.session_token == hash_session_token(raw_token),
            )
            .delete()
        )
        db.commit()
    clear_session_cookie(response)
    return {"message": "Logged out successfully"}
