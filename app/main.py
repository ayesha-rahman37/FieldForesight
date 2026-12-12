from contextlib import asynccontextmanager
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base, IS_PRODUCTION, engine
from app import models as models_module  # noqa: F401
from app.models.advisory_history import AdvisoryHistory
from app.models.crop import Crop
from app.models.crop_variety import CropVariety
from app.models.explainability_cache import ExplainabilityCache
from app.models.forecast_cache import ForecastCache
from app.models.historical_yield import HistoricalYield
from app.models.mixed_cropping import MixedCroppingMapping
from app.models.model_metadata import ModelMetadata
from app.models.ndvi_cache import NDVICache
from app.models.prediction_history import PredictionHistory
from app.models.processed_dataset import ProcessedDataset
from app.models.region import Region
from app.models.risk_threshold import RiskThreshold
from app.models.role import Role
from app.models.session import UserSession
from app.models.user import User
from app.models.user_preference import UserPreference
from app.models.weather_forecast_cache import WeatherForecastCache
from app.routes import (
    admin,
    auth,
    crops,
    crop_plan,
    data_sources,
    environmental_data,
    historical_data,
    history,
    mixed_crop,
    prediction,
    regions,
)
from app.routes.advisory_risk import router as advisory_risk_router
from app.routes.chat import router as chat_router
from app.routes.community import router as community_router
from app.routes.data_ownership import router as data_ownership_router
from app.routes.explainability import router as explainability_router
from app.routes.ndvi import router as ndvi_router
from app.routes.seasonal_yield import router as seasonal_yield_router
from app.routes.farm_plans import router as farm_plans_router
from app.routes.personalization import router as personalization_router
from app.routes.scenario_planner import router as scenario_planner_router
from app.routes.varieties import router as varieties_router
from app.routes.webhook_news import router as webhook_news_router
from app.routes.weather import router as weather_router
from app.routes.daily_actions import router as daily_actions_router
from app.routes.rulebook import router as rulebook_router
from app.scripts.load_data import load_data
from app.scripts.seed_samir_data import seed_samir_data


def initialize_database():
    Base.metadata.create_all(bind=engine)
    try:
        seed_samir_data()
    except Exception as exc:
        print(f"Warning: seed_samir_data failed: {exc}")
    # The loader replaces historical data. Do not run it at production startup.
    if not IS_PRODUCTION:
        try:
            load_data()
        except Exception as exc:
            print(f"Warning: load_data failed: {exc}")
    try:
        from app.services.graph_service import seed_agricultural_knowledge_graph
        seed_agricultural_knowledge_graph()
    except Exception as exc:
        print(f"Warning: seed_agricultural_knowledge_graph failed: {exc}")


def _validate_rulebook_at_startup() -> None:
    """Block startup on structural rulebook errors (Phase 1 guard).

    Bangla/English number mismatches are reported, not blocked on.
    """
    import sys as _sys
    from pathlib import Path as _Path

    repo_root = _Path(__file__).resolve().parent.parent
    if str(repo_root) not in _sys.path:
        _sys.path.insert(0, str(repo_root))
    from rulebook.validate_rulebook import validate_file

    errors, mismatches = validate_file(repo_root / "rulebook" / "rules.yaml")
    for mismatch in mismatches:
        print(f"rulebook BN/EN mismatch (report only): {mismatch}")
    if errors:
        raise RuntimeError(f"Rulebook validation failed: {errors}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    _validate_rulebook_at_startup()
    initialize_database()
    try:
        from app.services.graph_service import check_graph_connection

        graph_status = check_graph_connection()
        if graph_status.get("stale"):
            print(
                "Warning: Neo4j rule content is stale vs rulebook "
                f"(graph={graph_status.get('graph_rulebook_version')} "
                f"rulebook={graph_status.get('rulebook_version')}); "
                "run scripts/seed_graph.py"
            )
    except Exception as exc:
        print(f"Warning: graph rulebook-version check failed: {exc}")
    try:
        from app.database import SessionLocal as _SL
        from app.services.forecast_catalog import forecast_catalog as _catalog
        from app.models.model_metadata import ModelMetadata as _MM
        from app.services.seasonal_dataset import DATASET_VERSION as _DV

        _db = _SL()
        try:
            with _catalog(_db) as model_db:
                _n = model_db.query(_MM).filter(_MM.dataset_version == _DV).count()
        finally:
            _db.close()
        if _n == 0:
            print(
                "WARNING: No seasonal yield models trained "
                f"(dataset {_DV}). Predictions will return 404. "
                "Run: python -m app.scripts.bootstrap_seasonal_models"
            )
    except Exception as exc:
        print(f"Warning: seasonal model status check failed: {exc}")
    yield


_IS_PRODUCTION_EARLY = (
    os.getenv("ENVIRONMENT", "").strip().lower() == "production"
    or os.getenv("RENDER", "").strip().lower() == "true"
)

app = FastAPI(
    title="FieldForesight API",
    version="1.0",
    lifespan=lifespan,
    docs_url=None if _IS_PRODUCTION_EARLY else "/docs",
    redoc_url=None if _IS_PRODUCTION_EARLY else "/redoc",
    openapi_url=None if _IS_PRODUCTION_EARLY else "/openapi.json",
)

# NOTE: No SQLAdmin/browser DB panel is mounted. PostgreSQL is used
# directly via SQLAlchemy (app/database.py); DB administration happens
# with psql / the /api/admin JSON API (admin-role gated), never an
# unauthenticated web panel.

frontend_origin = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
_is_production = (
    os.getenv("ENVIRONMENT", "").strip().lower() == "production"
    or os.getenv("RENDER", "").strip().lower() == "true"
)
if _is_production:
    # Production: explicit configured origin only, HTTPS enforced (#4).
    if not frontend_origin.startswith("https://"):
        print(f"WARNING: FRONTEND_ORIGIN {frontend_origin!r} is not HTTPS in production")
    origins = [frontend_origin]
    _origin_regex = None
else:
    origins = list(
        dict.fromkeys(
            [
                frontend_origin,
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "http://localhost:3000",
                "http://127.0.0.1:3000",
                "http://localhost:4173",
                "http://127.0.0.1:4173",
            ]
        )
    )
    _origin_regex = r"https?://(localhost|127\.0\.0\.1)(:\d+)?"

from app.middleware.rate_limiter import SlidingWindowRateLimiter
from app.middleware.security import (
    AdminIPAllowlistMiddleware,
    BodySizeLimitMiddleware,
    SecurityHeadersMiddleware,
)

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(BodySizeLimitMiddleware)
app.add_middleware(AdminIPAllowlistMiddleware)
app.add_middleware(SlidingWindowRateLimiter)
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=_origin_regex,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "Accept-Language",
                   "X-API-Key", "X-Webhook-Secret", "Last-Event-ID"],
)

app.include_router(history.router, prefix="/api", tags=["Prediction History"])
app.include_router(community_router, prefix="/api/community", tags=["Community"])
app.include_router(data_ownership_router, prefix="/api/data-ownership", tags=["Data Ownership"])
app.include_router(explainability_router, prefix="/api/explain", tags=["Explainability"])
app.include_router(scenario_planner_router, prefix="/api/scenario", tags=["Scenario Planner"])
app.include_router(personalization_router, prefix="/api/personalization", tags=["Personalization"])
app.include_router(ndvi_router, prefix="/api/ndvi", tags=["NDVI"])
app.include_router(prediction.router, prefix="/api", tags=["Prediction"])
app.include_router(seasonal_yield_router, prefix="/api", tags=["Seasonal Yield"])
from app.routes.public_updates import router as public_updates_router
app.include_router(public_updates_router)
app.include_router(farm_plans_router, prefix="/api", tags=["Farm Plans"])
from app.routes.account import router as account_router
from app.routes.docs_module import router as docs_module_router
app.include_router(docs_module_router)
app.include_router(account_router)
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(admin.router, prefix="/api/admin", tags=["Admin"])
app.include_router(crops.router, prefix="/api", tags=["Crops"])
app.include_router(crop_plan.router, prefix="/api", tags=["Crop Plan"])
app.include_router(regions.router, prefix="/api", tags=["Regions"])
app.include_router(historical_data.router, prefix="/api", tags=["Historical Data"])
app.include_router(mixed_crop.router, prefix="/api", tags=["Mixed Cropping"])
app.include_router(advisory_risk_router, prefix="/api", tags=["Advisory & Risk"])
app.include_router(varieties_router, prefix="/api", tags=["Varieties"])
app.include_router(data_sources.router, prefix="/api/data-sources", tags=["Data Sources"])
app.include_router(environmental_data.router, prefix="/api/environmental-data", tags=["Environmental Data"])
app.include_router(chat_router, prefix="/api/chat", tags=["Chat"])
app.include_router(webhook_news_router)
app.include_router(weather_router, prefix="/api", tags=["Weather"])
app.include_router(daily_actions_router, prefix="/api", tags=["Daily Actions"])
app.include_router(rulebook_router, prefix="/api", tags=["Rulebook"])


from starlette.requests import Request
from starlette.responses import JSONResponse
from app.mcp_server import mcp

from hmac import compare_digest

class MCPAuthMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            req = Request(scope, receive)
            # Multiple valid keys supported (rotation): MCP_API_KEYS is a
            # comma-separated list; legacy MCP_API_KEY still honored (#7).
            expected_keys = {
                k.strip()
                for k in os.getenv("MCP_API_KEYS", "").split(",")
                if k.strip()
            }
            legacy = os.getenv("MCP_API_KEY", "").strip()
            if legacy:
                expected_keys.add(legacy)
            client_key = req.headers.get("x-api-key")
            auth_header = req.headers.get("authorization", "")
            if not client_key and auth_header.startswith("Bearer "):
                client_key = auth_header[7:].strip()

            key_ok = bool(client_key) and any(
                compare_digest(client_key.encode(), k.encode()) for k in expected_keys
            )
            if not expected_keys or not key_ok:
                response = JSONResponse(
                    {"detail": "Unauthorized: Invalid or missing MCP API key header ('x-api-key')"},
                    status_code=401,
                )
                await response(scope, receive, send)
                return

        await self.app(scope, receive, send)

mcp_sse_app = mcp.sse_app()
app.mount("/api/mcp", MCPAuthMiddleware(mcp_sse_app))


@app.get("/")
def root():
    return {
        "message": "FieldForesight API is running",
        "version": "1.0",
        "docs": None if _IS_PRODUCTION_EARLY else "/docs",
        "mcp_sse": "/api/mcp/sse",
    }
