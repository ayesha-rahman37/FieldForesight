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
from app.services.security import hash_password  # noqa: E402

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
        "email_verified": True,
        "hd": "example.com",
        "name": "Test Farmer",
        "picture": "https://example.com/private-picture",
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


def test_missing_client_id_returns_503(env, monkeypatch):
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    _mock_verify(monkeypatch, claims=_claims())
    res = env["client"].post("/api/auth/oauth/google", json={"credential": "x.y.z"})
    assert res.status_code == 503
    assert "FieldForesight password" in res.json()["detail"]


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
    assert user.username.startswith("farmer_") and "@" not in user.username
    assert "Test Farmer" not in user.username
    assert "private-picture" not in res.text
    db.close()

    # Cookie authenticates /me (hash compared server-side).
    me = env["client"].get("/api/auth/me")
    assert me.status_code == 200 and me.json()["email"] == "farmer@example.com"


def test_second_login_reuses_sub_without_updates(env, monkeypatch):
    _mock_verify(monkeypatch, claims=_claims())
    c = env["client"]
    assert c.post("/api/auth/oauth/google", json={"credential": "t"}).status_code == 200
    _mock_verify(monkeypatch, claims=_claims(email="other@gmail.com"))
    assert c.post("/api/auth/oauth/google", json={"credential": "t"}).status_code == 200
    db = env["Session"]()
    assert db.query(User).one().email == "farmer@example.com"
    db.close()


def test_email_match_with_different_sub_conflict_409(env, monkeypatch):
    db = env["Session"]()
    db.add(User(username="pre", email="farmer@example.com", google_sub="other-sub",
                password_hash="x", role_id=1, is_active=True))
    db.commit(); db.close()
    _mock_verify(monkeypatch, claims=_claims())
    res = env["client"].post("/api/auth/oauth/google", json={"credential": "t"})
    assert res.status_code == 409


def _local_user(env, email="farmer@example.com", active=True, google_sub=None):
    with env["Session"]() as db:
        db.add(User(username="local", email=email, google_sub=google_sub,
                    password_hash=hash_password("fixture-password"), role_id=1, is_active=active))
        db.commit()


def _sign_in_local(client):
    return client.post("/api/auth/login", json={"username": "local", "password": "fixture-password"})


def test_existing_password_account_is_not_automatically_linked(env, monkeypatch):
    _local_user(env, email="Farmer@Example.com")
    _mock_verify(monkeypatch, claims=_claims())
    res = env["client"].post("/api/auth/oauth/google", json={"credential": "fixture"})
    assert res.status_code == 409 and "Edit profile" in res.json()["detail"]
    assert "set-cookie" not in res.headers
    with env["Session"]() as db:
        assert db.query(User).one().google_sub is None
        assert db.query(UserSession).count() == 0
    assert _sign_in_local(env["client"]).status_code == 200


@pytest.mark.parametrize("verified", [False, None, "true"])
def test_new_google_login_requires_verified_email(env, monkeypatch, verified):
    _mock_verify(monkeypatch, claims=_claims(email_verified=verified))
    res = env["client"].post("/api/auth/oauth/google", json={"credential": "fixture"})
    assert res.status_code == 400 and "set-cookie" not in res.headers
    with env["Session"]() as db:
        assert db.query(User).count() == db.query(UserSession).count() == 0


def test_unmanaged_mailbox_cannot_be_used_for_automatic_signup(env, monkeypatch):
    _mock_verify(monkeypatch, claims=_claims(hd=None))
    res = env["client"].post("/api/auth/oauth/google", json={"credential": "fixture"})
    assert res.status_code == 400 and "Google Workspace" in res.json()["detail"]
    with env["Session"]() as db:
        assert db.query(User).count() == 0


def test_inactive_google_user_cannot_sign_in(env, monkeypatch):
    _local_user(env, active=False, google_sub="google-sub-123")
    _mock_verify(monkeypatch, claims=_claims())
    res = env["client"].post("/api/auth/oauth/google", json={"credential": "fixture"})
    assert res.status_code == 403 and "set-cookie" not in res.headers
    with env["Session"]() as db:
        assert db.query(UserSession).count() == 0


def test_google_link_requires_authenticated_session(env, monkeypatch):
    _local_user(env)
    _mock_verify(monkeypatch, claims=_claims())
    res = env["client"].post("/api/auth/oauth/google/link",
                             json={"credential": "fixture", "password": "fixture-password"})
    assert res.status_code == 401
    with env["Session"]() as db:
        assert db.query(User).one().google_sub is None


@pytest.mark.parametrize(("password", "claims"), [
    ("wrong-password", {}),
    ("fixture-password", {"email": "different@example.com"}),
    ("fixture-password", {"email_verified": False}),
])
def test_google_link_leaves_account_unchanged_when_confirmation_fails(env, monkeypatch, password, claims):
    _local_user(env)
    assert _sign_in_local(env["client"]).status_code == 200
    _mock_verify(monkeypatch, claims=_claims(**claims))
    res = env["client"].post("/api/auth/oauth/google/link",
                             json={"credential": "fixture", "password": password})
    assert res.status_code == 400 and "set-cookie" not in res.headers
    with env["Session"]() as db:
        assert db.query(User).one().google_sub is None
        assert db.query(UserSession).count() == 1


def test_google_link_provider_error_keeps_current_session(env, monkeypatch):
    _local_user(env)
    client = env["client"]
    assert _sign_in_local(client).status_code == 200
    _mock_verify(monkeypatch, exc=ValueError("Google credential not available"))
    response = client.post(
        "/api/auth/oauth/google/link",
        json={"credential": "fixture", "password": "fixture-password"},
    )
    assert response.status_code == 400
    assert "set-cookie" not in response.headers
    assert client.get("/api/auth/me").status_code == 200
    with env["Session"]() as db:
        assert db.query(User).one().google_sub is None


def test_explicit_profile_link_preserves_password_and_enables_google_sign_in(env, monkeypatch):
    _local_user(env)
    c = env["client"]
    assert _sign_in_local(c).status_code == 200
    assert c.get("/api/auth/me").json()["google_linked"] is False
    _mock_verify(monkeypatch, claims=_claims())
    res = c.post("/api/auth/oauth/google/link",
                 json={"credential": "fixture", "password": "fixture-password"})
    assert res.status_code == 200 and res.json() == {"google_linked": True}
    assert "set-cookie" not in res.headers
    assert c.get("/api/auth/me").json()["google_linked"] is True
    assert "google_sub" not in c.get("/api/auth/me").json()
    assert c.post("/api/auth/logout").status_code == 200
    assert c.post("/api/auth/oauth/google", json={"credential": "fixture"}).status_code == 200
    assert _sign_in_local(c).status_code == 200
    with env["Session"]() as db:
        assert db.query(User).one().google_sub == "google-sub-123"


def test_profile_link_cannot_replace_existing_google_subject(env, monkeypatch):
    _local_user(env, google_sub="already-linked")
    assert _sign_in_local(env["client"]).status_code == 200
    _mock_verify(monkeypatch, claims=_claims())
    res = env["client"].post("/api/auth/oauth/google/link",
                             json={"credential": "fixture", "password": "fixture-password"})
    assert res.status_code == 409
    with env["Session"]() as db:
        assert db.query(User).one().google_sub == "already-linked"


def test_cookie_secure_by_default(monkeypatch):
    monkeypatch.delenv("COOKIE_SECURE", raising=False)
    assert auth_service._cookie_secure() is True
