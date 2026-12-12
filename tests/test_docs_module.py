from datetime import datetime, timedelta, timezone

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.models.role import Role
from app.routes.docs_module import DocsPublication, router
from app.services.auth_service import get_current_admin, get_current_user


@pytest.fixture
def docs_client():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    DocsPublication.__table__.create(engine)
    Role.__table__.create(engine)
    with Session(engine) as session:
        session.add(Role(id=41, name="farmer"))
        session.commit()
    app = FastAPI()
    app.include_router(router)

    def database_override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = database_override
    with TestClient(app) as client:
        yield client, app
    engine.dispose()


def change(revision=0, action="publish", body="Current public preview", **settings):
    return {
        "revision": revision,
        "action": action,
        "settings": {"enabled": True, **settings},
        "content": {"sections": [{"id": "problem", "title": "Problem", "body": body}], "contributors": []},
    }


def test_public_default_does_not_require_login_but_admin_actions_do(docs_client):
    client, _ = docs_client
    response = client.get("/api/docs-module")
    assert response.json() == {"content": None}
    assert "no-store" in response.headers["Cache-Control"]
    assert client.get("/api/docs-module/admin").status_code in {401, 403}
    assert client.put("/api/docs-module/admin", json=change()).status_code in {401, 403}


def test_draft_is_private_and_publication_switches_atomically(docs_client):
    client, app = docs_client
    app.dependency_overrides[get_current_admin] = lambda: object()
    assert client.put("/api/docs-module/admin", json=change(action="draft", body="Unpublished draft")).status_code == 200
    assert client.get("/api/docs-module").json() == {"content": None}
    assert client.put("/api/docs-module/admin", json=change()).status_code == 409
    published = client.put("/api/docs-module/admin", json=change(1))
    assert published.status_code == 200
    assert client.get("/api/docs-module").json()["content"]["sections"][0]["body"] == "Current public preview"
    assert client.put("/api/docs-module/admin", json=change(2, "draft", "New private draft")).status_code == 200
    assert client.get("/api/docs-module").json()["content"]["sections"][0]["body"] == "Current public preview"


def test_public_availability_is_enforced_on_server(docs_client):
    client, app = docs_client
    app.dependency_overrides[get_current_admin] = lambda: object()
    now = datetime.now(timezone.utc)
    assert client.put("/api/docs-module/admin", json=change()).status_code == 200
    for index, settings in enumerate([
        {"enabled": False},
        {"starts_at": (now + timedelta(hours=1)).isoformat()},
        {"ends_at": (now - timedelta(hours=1)).isoformat()},
    ], start=1):
        assert client.put("/api/docs-module/admin", json=change(index, "visibility", **settings)).status_code == 200
        closed = client.get("/api/docs-module")
        assert closed.status_code == 404
        assert "Current public preview" not in closed.text
        assert "no-store" in closed.headers["Cache-Control"]
        assert client.get("/api/docs-module/admin").status_code == 200
    window = {"starts_at": (now - timedelta(hours=1)).isoformat(), "ends_at": (now + timedelta(hours=1)).isoformat()}
    assert client.put("/api/docs-module/admin", json=change(4, "visibility", **window)).status_code == 200
    assert client.get("/api/docs-module").status_code == 200


def test_rejects_reversed_or_naive_window_and_non_https_image(docs_client):
    client, app = docs_client
    app.dependency_overrides[get_current_admin] = lambda: object()
    bad = change(action="visibility", starts_at="2026-12-20T00:00:00Z", ends_at="2026-12-19T00:00:00Z")
    assert client.put("/api/docs-module/admin", json=bad).status_code == 422
    assert client.put("/api/docs-module/admin", json=change(action="visibility", starts_at="2026-12-20T00:00:00")).status_code == 422
    bad = change()
    bad["content"]["contributors"] = [{"name": "Example", "role": "Member", "image_url": "javascript:alert(1)"}]
    assert client.put("/api/docs-module/admin", json=bad).status_code == 422


def test_farmer_cannot_read_or_change_publishing_settings(docs_client):
    client, app = docs_client
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(role_id=41)
    assert client.get("/api/docs-module/admin").status_code == 403
    assert client.put("/api/docs-module/admin", json=change()).status_code == 403
