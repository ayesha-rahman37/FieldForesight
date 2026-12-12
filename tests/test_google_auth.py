"""Google OAuth security tests (spec: no unverified fallback, hash sessions).

google.oauth2.id_token.verify_oauth2_token is mocked — no network and no
real Google calls. Forged/expired/wrong-audience cases must all be 401
with NO user provisioned and NO session created.
"""

import base64
import hashlib
import json
import time

import pytest

pytest.importorskip("google.oauth2.id_token")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.database import Base, get_db  # noqa: E402
from app.models.role import Role  # noqa: E402
from app.models.session import UserSession  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.user_preference import UserPreference  # noqa: E402
from app.routes.auth import router as auth_router  # noqa: E402
from app.services import auth_service  # noqa: E402

CLIENT_ID = "test-client-id.apps.googleusercontent.com"


@pytest.fixture()
def env(monkeypatch):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENT_ID)
    # httpx will not send Secure cookies to http://testserver; production
    # default remains Secure (COOKIE_SECURE unset -> true, asserted below).
    monkeypatch.setenv("COOKIE_SECURE", "false")
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[Role.__table__, User.__table__, UserPreference.__table__, UserSession.__table__])
    Session = sessionmaker(bind=engine)
    db = Session()
    db.add(Role(id=1, name="farmer"))
    db.commit()

    def override_get_db():
        session = Session()
        try:
            yield session
        finally:
            session.close()

    app = FastAPI()
    app.include_router(auth_router, prefix="/api/auth")
    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    return {"client": client, "db": db, "Session": Session}


def _claims(**over):
    claims = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "exp": int(time.time()) + 3600,
        "sub": "google-sub-123",
        "email": "farmer@example.com",
        "name": "Test Farmer",
    }
    claims.update(over)
    return claims


def _forged_jwt(claims):
    def enc(obj):
        raw = json.dumps(obj).encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return f"{enc({'alg': 'none'})}.{enc(claims)}.fakesig"


def _mock_verify(monkeypatch, claims=None, exc=None):
    import google.oauth2.id_token as id_token_mod

    def fake_verify(token, request, audience=None):
        assert audience == CLIENT_ID  # never None (spec #2)
        if exc is not None:
            raise exc
        return claims

    monkeypatch.setattr(id_token_mod, "verify_oauth2_token", fake_verify)


def test_forged_jwt_with_admin_email_rejected_no_fallback(env, monkeypatch):
    _mock_verify(monkeypatch, exc=ValueError("bad signature"))
    token = _forged_jwt(_claims(email="admin@fieldforesight.local"))
    res = env["client"].post("/api/auth/oauth/google", json={"credential": token})
    assert res.status_code == 401
    db = env["Session"]()
    assert db.query(User).count() == 0       # nothing provisioned from unverified payload
    assert db.query(UserSession).count() == 0
    db.close()


def test_expired_token_rejected(env, monkeypatch):
    _mock_verify(monkeypatch, claims=_claims(exp=int(time.time()) - 10))
    res = env["client"].post("/api/auth/oauth/google", json={"credential": "x.y.z"})
    assert res.status_code == 401


def test_wrong_audience_rejected(env, monkeypatch):
    _mock_verify(monkeypatch, claims=_claims(aud="someone-elses-client"))
    res = env["client"].post("/api/auth/oauth/google", json={"credential": "x.y.z"})
    assert res.status_code == 401


def test_wrong_issuer_rejected(env, monkeypatch):
    _mock_verify(monkeypatch, claims=_claims(iss="https://evil.example.com"))
    res = env["client"].post("/api/auth/oauth/google", json={"credential": "x.y.z"})
    assert res.status_code == 401


def test_missing_client_id_returns_500(env, monkeypatch):
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    _mock_verify(monkeypatch, claims=_claims())
    res = env["client"].post("/api/auth/oauth/google", json={"credential": "x.y.z"})
    assert res.status_code == 500
    assert res.json()["detail"] == "Google auth not configured"


def test_valid_google_token_creates_hashed_cookie_session(env, monkeypatch):
    _mock_verify(monkeypatch, claims=_claims())
    res = env["client"].post("/api/auth/oauth/google", json={"credential": "valid.jwt.here"})
    assert res.status_code == 200, res.text

    # httpOnly cookie carries the raw token; DB stores only its SHA-256.
    cookie = res.cookies.get(auth_service.SESSION_COOKIE_NAME)
    assert cookie
    assert "HttpOnly" in res.headers["set-cookie"]
    assert "samesite=lax" in res.headers["set-cookie"].lower()
    db = env["Session"]()
    session = db.query(UserSession).one()
    assert session.session_token == hashlib.sha256(cookie.encode()).hexdigest()
    assert session.session_token != cookie
    user = db.query(User).one()
    assert user.google_sub == "google-sub-123"
    db.close()

    # Cookie authenticates /me (hash compared server-side).
    me = env["client"].get("/api/auth/me")
    assert me.status_code == 200 and me.json()["email"] == "farmer@example.com"


def test_second_login_reuses_sub_and_links_email_account(env, monkeypatch):
    _mock_verify(monkeypatch, claims=_claims())
    c = env["client"]
    assert c.post("/api/auth/oauth/google", json={"credential": "t"}).status_code == 200
    assert c.post("/api/auth/oauth/google", json={"credential": "t"}).status_code == 200
    db = env["Session"]()
    assert db.query(User).count() == 1
    db.close()


def test_email_match_with_different_sub_conflict_409(env, monkeypatch):
    db = env["Session"]()
    db.add(User(username="pre", email="farmer@example.com", google_sub="other-sub",
                password_hash="x", role_id=1, is_active=True))
    db.commit(); db.close()
    _mock_verify(monkeypatch, claims=_claims())
    res = env["client"].post("/api/auth/oauth/google", json={"credential": "t"})
    assert res.status_code == 409


def test_email_match_with_empty_sub_gets_linked(env, monkeypatch):
    db = env["Session"]()
    db.add(User(username="pre", email="farmer@example.com", google_sub=None,
                password_hash="x", role_id=1, is_active=True))
    db.commit(); db.close()
    _mock_verify(monkeypatch, claims=_claims())
    res = env["client"].post("/api/auth/oauth/google", json={"credential": "t"})
    assert res.status_code == 200
    db = env["Session"]()
    assert db.query(User).one().google_sub == "google-sub-123"
    db.close()


def test_cookie_secure_by_default(monkeypatch):
    monkeypatch.delenv("COOKIE_SECURE", raising=False)
    assert auth_service._cookie_secure() is True
