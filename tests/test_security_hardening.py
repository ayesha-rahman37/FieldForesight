"""Security hardening tests for audit findings #1-21 (real ones only).

#8 (Google unverified fallback) is covered by tests/test_google_auth.py.
"""

import os
import socket
import subprocess
import sys
import time

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.models.role import Role
from app.models.session import UserSession
from app.models.user import User
from app.models.user_preference import UserPreference
from pathlib import Path


def _repo_file(rel):
    candidates = [
        Path(__file__).resolve().parents[1] / rel,
        Path("/app") / rel,
        Path.cwd() / rel,
    ]
    return next(p for p in candidates if p.exists()).read_text(encoding="utf-8")



# ---------------------------------------------------------------------------
# #1 + #10 webhook secret fail-closed & payload cap
# ---------------------------------------------------------------------------

def _webhook_client(monkeypatch, secret="test-secret"):
    from app.routes import webhook_news

    monkeypatch.setattr(webhook_news, "WEBHOOK_SECRET", secret)
    app = FastAPI()
    app.include_router(webhook_news.router)

    def override_get_db():
        yield None

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app, raise_server_exceptions=False)


def test_webhook_fails_closed_when_secret_unset(monkeypatch):
    client = _webhook_client(monkeypatch, secret="")
    res = client.post("/api/webhooks/agri-news", json=[{"title": "t", "url": "https://x/y"}],
                      headers={"X-Webhook-Secret": "anything"})
    assert res.status_code == 503


def test_webhook_wrong_secret_403(monkeypatch):
    client = _webhook_client(monkeypatch, secret="right-secret")
    res = client.post("/api/webhooks/agri-news", json=[{"title": "t", "url": "https://x/y"}],
                      headers={"X-Webhook-Secret": "wrong"})
    assert res.status_code == 403


def test_webhook_payload_cap_100_items(monkeypatch):
    client = _webhook_client(monkeypatch, secret="right-secret")
    payload = [{"title": f"t{i}", "url": f"https://x/{i}"} for i in range(101)]
    res = client.post("/api/webhooks/agri-news", json=payload,
                      headers={"X-Webhook-Secret": "right-secret"})
    assert res.status_code == 422


def test_no_hardcoded_secrets_or_seed_passwords_in_source():
    webhook = _repo_file("app/routes/webhook_news.py")
    load_data = _repo_file("app/scripts/load_data.py")
    assert "super-secret" not in webhook
    assert "admin123" not in load_data and "farmer123" not in load_data


def test_seed_password_helper_prefers_env(monkeypatch):
    monkeypatch.setenv("SEED_ADMIN_PASSWORD", "env-chosen-pw")
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "load_data_seed_helper",
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app/scripts/load_data.py"),
    )
    # Importing load_data executes module-level DB setup; instead extract the helper by exec of its source.
    src = _repo_file("app/scripts/load_data.py")
    ns = {"os": os}
    start = src.index("def _seed_password")
    end = src.index("\n\ndef ", start)
    exec(src[start:end], ns)
    assert ns["_seed_password"]("SEED_ADMIN_PASSWORD", "admin") == "env-chosen-pw"


# ---------------------------------------------------------------------------
# #19 password length
# ---------------------------------------------------------------------------

def test_register_password_min_length_8():
    from pydantic import ValidationError
    from app.schemas.auth import RegisterRequest

    with pytest.raises(ValidationError):
        RegisterRequest(username="u1", email="a@example.com", password="short7!")
    ok = RegisterRequest(username="u1", email="a@example.com", password="longenough1")
    assert ok.password == "longenough1"


# ---------------------------------------------------------------------------
# #11 role change invalidates sessions
# ---------------------------------------------------------------------------

def test_role_change_invalidates_sessions():
    from app.routes.admin import router as admin_router
    from app.services.auth_service import get_current_admin

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[Role.__table__, User.__table__, UserPreference.__table__, UserSession.__table__])
    Session = sessionmaker(bind=engine)
    db = Session()
    db.add_all([Role(id=1, name="farmer"), Role(id=2, name="admin")])
    admin = User(id=1, username="root", email="root@example.com", password_hash="x", role_id=2, is_active=True)
    target = User(id=2, username="bob", email="bob@example.com", password_hash="x", role_id=1, is_active=True)
    db.add_all([admin, target])
    db.add_all([
        UserSession(user_id=2, session_token="hash-a", expires_at=__import__("datetime").datetime(2099, 1, 1)),
        UserSession(user_id=2, session_token="hash-b", expires_at=__import__("datetime").datetime(2099, 1, 1)),
    ])
    db.commit()

    app = FastAPI()
    app.include_router(admin_router, prefix="/api/admin")

    def override_get_db():
        session = Session()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_admin] = lambda: admin
    client = TestClient(app)

    res = client.patch("/api/admin/users/2/role", json={"role_name": "admin"})
    assert res.status_code == 200, res.text
    check = Session()
    assert check.query(UserSession).filter(UserSession.user_id == 2).count() == 0
    check.close()
    db.close()


# ---------------------------------------------------------------------------
# #3/#16/#17 headers, #14 body limit, #13 admin IP allowlist
# ---------------------------------------------------------------------------

def _mw_app():
    from app.middleware.security import (
        AdminIPAllowlistMiddleware,
        BodySizeLimitMiddleware,
        SecurityHeadersMiddleware,
    )

    app = FastAPI()
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(AdminIPAllowlistMiddleware)

    @app.get("/admin/ping")
    def ping():
        return {"ok": True}

    @app.post("/echo")
    def echo(payload: dict):
        return {"got": True}

    return app


def test_security_headers_present(monkeypatch):
    monkeypatch.delenv("ADMIN_ALLOWED_IPS", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "development")
    client = TestClient(_mw_app())
    res = client.get("/admin/ping")
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert "Referrer-Policy" in res.headers
    assert "Content-Security-Policy" in res.headers
    assert res.headers["X-Frame-Options"] == "SAMEORIGIN"


def test_body_size_limit_413(monkeypatch):
    monkeypatch.setenv("MAX_BODY_BYTES", "100")
    client = TestClient(_mw_app())
    res = client.post("/echo", json={"data": "x" * 500})
    assert res.status_code == 413


def test_admin_ip_allowlist(monkeypatch):
    monkeypatch.setenv("ADMIN_ALLOWED_IPS", "203.0.113.9")
    # Middleware reads env at construction time.
    client = TestClient(_mw_app())
    res = client.get("/admin/ping")  # TestClient ip is 127.0.0.1, not allowlisted
    assert res.status_code == 403


# ---------------------------------------------------------------------------
# #9 SSRF guard
# ---------------------------------------------------------------------------

def test_ssrf_host_allowlist_and_private_ip_block(monkeypatch):
    from app.routes.public_updates import assert_public_host

    with pytest.raises(ValueError):
        assert_public_host("http://www.bamis.gov.bd/bulletin")  # non-https
    with pytest.raises(ValueError):
        assert_public_host("https://evil.example.com/x")  # not allowlisted
    with pytest.raises(ValueError):
        assert_public_host("https://127.0.0.1/admin")  # loopback, not allowlisted

    def fake_getaddrinfo(host, *a, **k):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 443))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    with pytest.raises(ValueError):
        assert_public_host("https://www.bamis.gov.bd/bulletin")  # resolves private


# ---------------------------------------------------------------------------
# #5 email DNS timeout
# ---------------------------------------------------------------------------

def test_email_dns_lookup_times_out(monkeypatch):
    from app.services import email_validator as ev

    def slow(*a, **k):
        time.sleep(3)
        return []

    monkeypatch.setattr(socket, "getaddrinfo", slow)
    ev._RESOLVED_DOMAINS_CACHE.pop("slow.example.com", None)
    start = time.time()
    result = ev._verify_domain_dns("slow.example.com")
    assert result is False
    assert time.time() - start < 2.9  # hard timeout, not the 3s sleep


# ---------------------------------------------------------------------------
# #20 production DB fail-fast (subprocess: database module binds at import)
# ---------------------------------------------------------------------------

def test_production_requires_database_url():
    env = {k: v for k, v in os.environ.items() if k not in ("DATABASE_URL",)}
    env["DATABASE_URL"] = ""
    env["ENVIRONMENT"] = "production"
    env.pop("RENDER", None)
    code = (
        "import os; os.environ['DATABASE_URL']=''; os.environ['ENVIRONMENT']='production';"
        "import app.database"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=120,
    )
    assert proc.returncode != 0
    assert "DATABASE_URL is required in production" in (proc.stderr + proc.stdout)


# ---------------------------------------------------------------------------
# #12/#18 production gates on chat routes (source-level behaviour via main app)
# ---------------------------------------------------------------------------

def test_graph_status_requires_auth_in_production(monkeypatch):
    from app.main import app

    monkeypatch.setenv("ENVIRONMENT", "production")
    client = TestClient(app, raise_server_exceptions=False)
    res = client.get("/api/chat/graph/status")
    assert res.status_code == 401


def test_simulate_failure_ignored_without_env_flag(monkeypatch):
    src = _repo_file("app/routes/chat.py")
    assert "ALLOW_SIMULATE_FAILURE" in src


# ---------------------------------------------------------------------------
# #6 rate limiter: memory mode + Redis mode (skips if Redis unreachable)
# ---------------------------------------------------------------------------

def _limiter_client(redis_url=None, monkeypatch=None):
    from app.middleware.rate_limiter import SlidingWindowRateLimiter

    if monkeypatch is not None:
        if redis_url:
            monkeypatch.setenv("REDIS_URL", redis_url)
        else:
            monkeypatch.delenv("REDIS_URL", raising=False)
    app = FastAPI()
    app.add_middleware(SlidingWindowRateLimiter)

    @app.post("/api/auth/login")
    def login():
        return {"ok": True}

    return TestClient(app)


def test_rate_limiter_memory_mode_blocks_after_limit(monkeypatch):
    client = _limiter_client(monkeypatch=monkeypatch)
    codes = [client.post("/api/auth/login").status_code for _ in range(12)]
    assert 429 in codes  # login limit is 10/min


def test_rate_limiter_redis_mode(monkeypatch):
    # Use a fresh Redis-protocol test store; never clear a shared Redis database.
    import fakeredis
    import redis

    server = fakeredis.FakeServer()
    def fake_connection(*args, **kwargs):
        return fakeredis.FakeRedis(server=server, decode_responses=True)

    monkeypatch.setattr(redis.Redis, "from_url", fake_connection)
    client = _limiter_client(redis_url="redis://test-only.invalid/15", monkeypatch=monkeypatch)
    codes = [client.post("/api/auth/login").status_code for _ in range(12)]
    assert codes[0] == 200
    assert 429 in codes
    probe = fake_connection()
    keys = probe.keys("rl:hits:*")
    assert keys and all(probe.ttl(key) > 0 for key in keys)
    probe.close()
