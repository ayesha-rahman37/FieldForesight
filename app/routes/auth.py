from sqlalchemy import func
import math
import os
from datetime import datetime, timedelta, timezone
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.exc import IntegrityError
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
    GoogleLinkRequest,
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


GOOGLE_EXISTING_ACCOUNT = "Use your FieldForesight password, then link Google in Edit profile."
GOOGLE_UNAVAILABLE = "Google sign-in is unavailable. Use your FieldForesight password."


def _verified_google_identity(credential: str, *, invalid_status: int = 401) -> dict:
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    if not client_id:
        raise HTTPException(status_code=503, detail=GOOGLE_UNAVAILABLE)
    credential = credential.strip()
    if not credential or len(credential) > 8192:
        raise HTTPException(status_code=invalid_status, detail="Google authentication failed.")
    try:
        from google.oauth2 import id_token
        from google.auth.transport import requests as google_requests

        identity = id_token.verify_oauth2_token(credential, google_requests.Request(), client_id)
    except Exception:
        raise HTTPException(status_code=invalid_status, detail="Google authentication failed.") from None

    issuer = identity.get("iss")
    subject = identity.get("sub")
    expires = identity.get("exp")
    if (
        issuer not in ("accounts.google.com", "https://accounts.google.com")
        or identity.get("aud") != client_id
        or type(expires) not in (int, float)
        or not math.isfinite(expires)
        or expires <= datetime.now(timezone.utc).timestamp()
        or not isinstance(subject, str)
        or not subject.strip()
        or len(subject) > 255
    ):
        raise HTTPException(status_code=invalid_status, detail="Google authentication failed.")
    return identity


def _verified_google_email(identity: dict, *, authoritative: bool = False) -> str:
    email = identity.get("email")
    if identity.get("email_verified") is not True or not isinstance(email, str):
        raise HTTPException(status_code=400, detail="Use a Google account with a verified email address.")
    email = email.strip().lower()
    # Google has already verified this email; local DNS is neither necessary nor
    # sufficient to prove its owner. Don't do an additional third-party lookup.
    valid, _ = validate_email_address(email, verify_dns=False)
    if not valid or len(email) > 100:
        raise HTTPException(status_code=400, detail="Use a Google account with a verified email address.")
    # Without a Google-managed address, Google may not be authoritative for the
    # current mailbox owner. Reserve new account creation for Gmail/Workspace;
    # an existing account can deliberately link with a separate password check.
    if authoritative and not (
        email.endswith("@gmail.com") or (isinstance(identity.get("hd"), str) and identity["hd"].strip())
    ):
        raise HTTPException(status_code=400, detail="For a new Google sign-in, use Gmail or Google Workspace.")
    return email


@router.post("/oauth/google", response_model=TokenResponse)
def google_oauth_login(data: GoogleOAuthRequest, response: Response, db: Session = Depends(get_db)):
    identity = _verified_google_identity(data.credential.get_secret_value())
    subject = identity["sub"]
    # Once explicitly linked, the verified Google subject is the identity. An
    # email change in Google is not an account change here and isn't persisted.
    user = db.query(User).filter(User.google_sub == subject).first()
    if user is None:
        email = _verified_google_email(identity)
        if db.query(User.id).filter(func.lower(User.email) == email).first() is not None:
            raise HTTPException(status_code=409, detail=GOOGLE_EXISTING_ACCOUNT)
        email = _verified_google_email(identity, authoritative=True)
        try:
            farmer_role = db.query(Role).filter(Role.name == "farmer").first()
            if farmer_role is None:
                farmer_role = Role(name="farmer")
                db.add(farmer_role)
                db.flush()
            user = User(
                username=f"farmer_{secrets.token_hex(8)}",
                email=email,
                google_sub=subject,
                password_hash="oauth_managed_google",
                role_id=farmer_role.id,
                is_active=True,
            )
            db.add(user)
            db.flush()
            db.add(UserPreference(user_id=user.id, last_crop="Rice", last_region="Dhaka"))
            session_token = create_session(db, user.id)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=409, detail=GOOGLE_EXISTING_ACCOUNT) from None
    else:
        if not user.is_active:
            raise HTTPException(status_code=403, detail="User account is inactive")
        session_token = create_session(db, user.id)
        db.commit()

    set_session_cookie(response, session_token)
    return {"token_type": "cookie"}


@router.post("/oauth/google/link")
def link_google_account(
    data: GoogleLinkRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.google_sub is not None:
        raise HTTPException(status_code=409, detail="A Google account is already linked.")
    password = data.password.get_secret_value()
    saved_password_hash = current_user.password_hash
    if (
        not password
        or len(password) > 128
        or saved_password_hash == "oauth_managed_google"
        or not verify_password(password, saved_password_hash)
    ):
        raise HTTPException(status_code=400, detail="FieldForesight password is incorrect.")
    identity = _verified_google_identity(data.credential.get_secret_value(), invalid_status=400)
    email = _verified_google_email(identity)
    if email != current_user.email.strip().lower():
        raise HTTPException(status_code=400, detail="Use the same email for Google and FieldForesight.")
    subject = identity["sub"]
    if db.query(User.id).filter(User.google_sub == subject).first() is not None:
        raise HTTPException(status_code=409, detail="This Google account cannot be linked.")
    try:
        changed = db.query(User).filter(
            User.id == current_user.id,
            User.google_sub.is_(None),
            User.is_active.is_(True),
            User.email == current_user.email,
            User.password_hash == saved_password_hash,
        ).update({User.google_sub: subject}, synchronize_session=False)
        if changed != 1:
            db.rollback()
            raise HTTPException(status_code=409, detail="This Google account cannot be linked.")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This Google account cannot be linked.") from None
    return {"google_linked": True}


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
        "google_linked": current_user.google_sub is not None,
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
