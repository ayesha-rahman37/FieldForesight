import json
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from app.services.auth_service import get_current_user

router = APIRouter(dependencies=[Depends(get_current_user)])
ARTIFACT = Path(__file__).resolve().parents[1] / "data" / "seasonal_yield.local.json"


@lru_cache(maxsize=1)
def _load(mtime_ns: int):
    return json.loads(ARTIFACT.read_text(encoding="utf-8"))


@router.get("/seasonal-yield")
def seasonal_yield():
    try:
        report = _load(ARTIFACT.stat().st_mtime_ns)
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "Seasonal forecast is not available on this server yet.") from exc
    return {key: val for key, val in report.items() if key not in {"source_sha256", "observed_history"}}
