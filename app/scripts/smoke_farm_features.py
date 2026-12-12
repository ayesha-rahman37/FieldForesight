"""Smoke-test the seasonal and private-plan APIs using an isolated SQLite database."""

import argparse
import os
import tempfile
from pathlib import Path


def setup(path):
    # Override project environment before importing any application module.
    os.environ["DATABASE_URL"] = f"sqlite:///{path.as_posix()}"
    os.environ["NEO4J_URI"] = "bolt://127.0.0.1:1"
    os.environ["RENDER"] = "false"

    from app.database import Base, SessionLocal, engine
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    from app.routes import auth, crops, farm_plans, historical_data, history, regions, seasonal_yield
    from app.scripts.load_data import load_data

    # Only the routes needed for this preview; no network-bound services.
    app = FastAPI(title="FieldForesight Local Feature Preview")
    app.add_middleware(CORSMiddleware,
                       allow_origins=["http://127.0.0.1:5178", "http://localhost:5178"],
                       allow_methods=["*"], allow_headers=["*"])
    app.include_router(auth.router, prefix="/api/auth")
    for module in (crops, farm_plans, historical_data, history, regions, seasonal_yield):
        app.include_router(module.router, prefix="/api")
    from app.models.role import Role
    from app.models.user import User
    from app.services.security import hash_password

    Base.metadata.create_all(bind=engine)
    load_data()
    with SessionLocal() as db:
        role = db.query(Role).filter_by(name="farmer").first()
        if not role:
            role = Role(name="farmer")
            db.add(role)
            db.flush()
        for username in ("ff_demo_one", "ff_demo_two"):
            if not db.query(User).filter_by(username=username).first():
                db.add(User(username=username, email=f"{username}@example.com", role_id=role.id,
                            password_hash=hash_password("LocalDemo-2026"), is_active=True))
        db.commit()
    return app


def verify(app):
    from fastapi.testclient import TestClient

    with (
        TestClient(app, base_url="https://testserver") as guest,
        TestClient(app, base_url="https://testserver") as one,
        TestClient(app, base_url="https://testserver") as two,
    ):
        for browser, username in ((one, "ff_demo_one"), (two, "ff_demo_two")):
            login = browser.post("/api/auth/login", json={
                "username": username, "password": "LocalDemo-2026",
            })
            assert login.status_code == 200, login.status_code
            assert login.json() == {"token_type": "cookie"}
            assert browser.get("/api/auth/me").status_code == 200
        assert guest.get("/api/farm-plans").status_code == 401
        assert guest.get("/api/seasonal-yield").status_code == 401
        forecast = one.get("/api/seasonal-yield")
        assert forecast.status_code == 200, forecast.text
        report = forecast.json()
        assert report["train_years"][-1] < report["test_years"][0]
        assert report["forecast_year"] > report["test_years"][-1]
        assert any(f["crop"] == "Rice" and f["district"] == "Rangpur" and f["season"] == "Boro"
                   and f["trained_yield_t_ha"] > 0 for f in report["forecasts"])
        payload = {
            "crop": "Rice", "district": "Rangpur", "season": "Boro",
            "yield_t_ha": 4.5, "hectares": 1.2, "price_bdt_kg": 30,
            "production_bdt": 85000, "selling_bdt": 5000,
            "quote_date": "2026-01-01", "source": "Example mill quote",
        }
        assert one.post("/api/farm-plans", json={**payload, "user_id": 999}).status_code == 422
        assert one.post("/api/farm-plans", json={**payload, "hectares": -1}).status_code == 422
        assert one.post("/api/farm-plans", json={**payload, "quote_date": "2100-01-01"}).status_code == 422
        created = one.post("/api/farm-plans", json=payload)
        assert created.status_code == 201, created.text
        url = f"/api/farm-plans/{created.json()['id']}"
        assert one.get(url).json()["inputs"] == payload
        assert len(one.get("/api/farm-plans").json()) == 1
        assert two.get("/api/farm-plans").json() == []
        assert two.get(url).status_code == 404
        assert guest.get("/api/regions").status_code == 200
    print("PASS: seasonal forecast, existing regions route, farm-plan create/list/read, validation and account isolation")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", metavar="PORT", type=int, help="Run a loopback-only preview in a temporary database")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="fieldforesight-preview-") as folder:
        try:
            app = setup(Path(folder) / "test.db")
            if args.serve:
                import uvicorn
                uvicorn.run(app, host="127.0.0.1", port=args.serve)
            else:
                verify(app)
        finally:
            from app.database import engine
            engine.dispose()


if __name__ == "__main__":
    main()
