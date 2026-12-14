"""Today's Actions API: GET /api/daily-actions?plan_id=<id>

Auth required; a user can only read their own crop plans (404 otherwise).
Covered by the global SlidingWindowRateLimiter middleware in app.main.
"""

from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.crop_plan import CropPlan
from app.models.crop_variety import CropVariety
from app.models.user import User
from app.routes.crop_plan import _compute_expected_harvest
from app.services.auth_service import get_current_user
from app.services.daily_actions_service import build_daily_actions, get_rule_meta
from app.services.dhaka_time import dhaka_today
from app.services.general_crop_guidance import GeneralCropGuidance
from app.services.weather_forecast_service import fetch_weather_forecast

router = APIRouter(tags=["Daily Actions"])


class ForecastEvidence(BaseModel):
    date: Optional[str] = None
    variable: Optional[str] = None
    value: Optional[float] = None
    comparison: Optional[str] = None
    threshold: Optional[Any] = None


class DailyAction(BaseModel):
    id: str
    category: Optional[str] = None
    section: Optional[str] = None
    title_bn: Optional[str] = None
    title_en: Optional[str] = None
    advice_bn: Optional[str] = None
    advice_en: Optional[str] = None
    why_bn: Optional[str] = None
    why_en: Optional[str] = None
    priority: int = 0
    forecast_evidence: List[ForecastEvidence] = []
    trigger_dates: List[str] = []
    source_doc: Optional[str] = None
    verified: bool = False
    verified_by: Optional[str] = None


class DailyActionsResponse(BaseModel):
    actions: List[DailyAction]
    forecast_available: bool
    fetched_at: Optional[str] = None
    rules_enabled_count: int
    rules_disabled_count: int
    message_bn: Optional[str] = None
    message_en: Optional[str] = None
    general_guidance: Optional[GeneralCropGuidance] = None


def _load_owned_plan(db: Session, user_id: int, plan_id: int) -> CropPlan:
    plan = (
        db.query(CropPlan)
        .filter(CropPlan.id == plan_id, CropPlan.user_id == user_id)
        .first()
    )
    if not plan:
        raise HTTPException(status_code=404, detail="Crop plan not found")
    return plan


def _latest_active_plan(db: Session, user_id: int) -> Optional[CropPlan]:
    return (
        db.query(CropPlan)
        .filter(CropPlan.user_id == user_id, CropPlan.is_active.is_(True))
        .order_by(CropPlan.created_at.desc())
        .first()
    )


def _plan_dict(db: Session, plan: CropPlan) -> Dict[str, Any]:
    """Plan fields for the service, with expected harvest computed
    from the variety maturity when not stored (same as crop-plan route)."""
    expected = plan.expected_harvest_date
    if expected is None:
        variety = (
            db.query(CropVariety)
            .filter(
                CropVariety.crop.ilike(plan.crop),
                CropVariety.variety_code.ilike(plan.variety_code),
            )
            .first()
        )
        if variety is not None:
            expected = _compute_expected_harvest(plan.sowing_date, variety.maturity_days)
    return {
        "id": plan.id,
        "crop": plan.crop,
        "season": plan.season,
        "district": plan.district,
        "variety_code": plan.variety_code,
        "sowing_date": plan.sowing_date,
        "expected_harvest_date": expected,
        "harvested_at": getattr(plan, "harvested_at", None),
    }


@router.get("/daily-actions", response_model=DailyActionsResponse)
async def get_daily_actions(
    plan_id: Optional[int] = Query(None, description="Crop plan id; defaults to latest active plan"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if plan_id is not None:
        plan = _load_owned_plan(db, current_user.id, plan_id)
    else:
        plan = _latest_active_plan(db, current_user.id)

    meta, meta_source = get_rule_meta()

    if plan is None:
        result = build_daily_actions(None, None, today=dhaka_today(), meta=meta, meta_source=meta_source)
        return DailyActionsResponse(**result)

    plan_data = _plan_dict(db, plan)
    forecast = await fetch_weather_forecast(plan.district, 7, db)
    result = build_daily_actions(
        plan_data, forecast, today=dhaka_today(), meta=meta, meta_source=meta_source
    )
    return DailyActionsResponse(**result)
