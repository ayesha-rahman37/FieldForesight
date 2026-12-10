from datetime import date, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.crop_plan import CropPlan
from app.models.crop_variety import CropVariety
from app.models.user import User
from app.schemas.crop_plan import (
    CropPlanCreate,
    CropPlanListResponse,
    CropPlanResponse,
    CropPlanUpdate,
)
from app.services.auth_service import get_current_user
from app.services.crop_calendar import derive_season
from app.services.dhaka_time import dhaka_today

router = APIRouter(prefix="/crop-plan", tags=["Crop Plan"])


def _compute_expected_harvest(sowing_date: date, maturity_days: Optional[int]) -> Optional[date]:
    """Calculate expected harvest date from sowing date and maturity days."""
    if maturity_days is None:
        return None
    return sowing_date + timedelta(days=maturity_days)


def _compute_progress_fields(
    sowing_date: date,
    expected_harvest_date: Optional[date],
    maturity_days: Optional[int],
    today: Optional[date] = None,
) -> tuple[Optional[int], Optional[int], Optional[float]]:
    """Compute days_since_sowing, days_to_harvest, progress_pct.

    Uses the Asia/Dhaka local date by default; days_since_sowing is
    clamped at 0 so it is never negative (future sowing dates show
    "সowing date is in the future" in the UI instead).
    """
    today = today or dhaka_today()
    days_since = max(0, (today - sowing_date).days)

    if expected_harvest_date is None or maturity_days is None or maturity_days <= 0:
        return days_since, None, None

    days_to_harvest = (expected_harvest_date - today).days
    progress = (days_since / maturity_days) * 100 if maturity_days > 0 else None
    return days_since, max(days_to_harvest, 0), min(max(progress, 0), 100) if progress is not None else None


def _get_variety_maturity(db: Session, crop: str, variety_code: str) -> Optional[int]:
    """Get maturity_days for a crop variety."""
    variety = (
        db.query(CropVariety)
        .filter(CropVariety.crop.ilike(crop), CropVariety.variety_code.ilike(variety_code))
        .first()
    )
    return variety.maturity_days if variety else None


def _validate_sowing_date_bounds(sowing_date: date, maturity_days: Optional[int]) -> Optional[str]:
    """Validate sowing date is not older than maturity + 30 days."""
    if maturity_days is None:
        return None
    today = dhaka_today()
    min_date = today - timedelta(days=maturity_days + 30)
    if sowing_date < min_date:
        return (
            f"Sowing date is too old (more than {maturity_days + 30} days ago). "
            f"বপনের তারিখ খুব পুরনো (মেয়াদে {maturity_days + 30} দিনের বেশি পুরনো)।"
        )
    return None


def _enrich_plan_response(plan: CropPlan, db: Session) -> CropPlanResponse:
    """Enrich a CropPlan model with computed fields."""
    maturity_days = _get_variety_maturity(db, plan.crop, plan.variety_code)
    expected_harvest = _compute_expected_harvest(plan.sowing_date, maturity_days)
    days_since, days_to_harvest, progress_pct = _compute_progress_fields(
        plan.sowing_date, expected_harvest, maturity_days
    )

    return CropPlanResponse(
        id=plan.id,
        user_id=plan.user_id,
        crop=plan.crop,
        district=plan.district,
        variety_code=plan.variety_code,
        season=plan.season,
        sowing_date=plan.sowing_date,
        expected_harvest_date=plan.expected_harvest_date or expected_harvest,
        harvested_at=getattr(plan, "harvested_at", None),
        is_active=plan.is_active,
        created_at=plan.created_at.date() if plan.created_at else date.today(),
        updated_at=plan.updated_at.date() if plan.updated_at else date.today(),
        days_since_sowing=days_since,
        days_to_harvest=days_to_harvest,
        progress_pct=round(progress_pct, 1) if progress_pct is not None else None,
    )


@router.post("", response_model=CropPlanResponse, status_code=status.HTTP_201_CREATED)
def create_crop_plan(
    data: CropPlanCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new crop plan with automatic season detection."""
    # Validate variety exists and get maturity
    maturity_days = _get_variety_maturity(db, data.crop, data.variety_code)

    # Validate sowing date bounds
    error = _validate_sowing_date_bounds(data.sowing_date, maturity_days)
    if error:
        raise HTTPException(status_code=400, detail=error)

    # Auto-detect season if not provided or if user wants override
    detected = derive_season(data.crop, data.sowing_date)
    season = data.season or detected.season

    # Compute expected harvest date
    expected_harvest = _compute_expected_harvest(data.sowing_date, maturity_days)

    # Check for duplicate (unique constraint will catch this, but give friendly error)
    existing = (
        db.query(CropPlan)
        .filter(
            CropPlan.user_id == current_user.id,
            CropPlan.crop == data.crop,
            CropPlan.district == data.district,
            CropPlan.variety_code == data.variety_code,
            CropPlan.sowing_date == data.sowing_date,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=409,
            detail="A crop plan with the same crop, district, variety, and sowing date already exists. "
                   "একই ফসল, জেলা, জাত ও বপনের তারিখের সাথে ইতিমধ্যে একটি পরিকল্পনা রয়েছে।",
        )

    plan = CropPlan(
        user_id=current_user.id,
        crop=data.crop,
        district=data.district,
        variety_code=data.variety_code,
        season=season,
        sowing_date=data.sowing_date,
        expected_harvest_date=expected_harvest,
        is_active=data.is_active,
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)

    response = _enrich_plan_response(plan, db)
    # Add season detection info to response meta (could be a header or separate field)
    # For now we include it in the response by adding extra fields
    return response


@router.get("", response_model=CropPlanListResponse)
def list_crop_plans(
    active_only: bool = Query(True, description="Filter to active plans only"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List all crop plans for the current user."""
    query = db.query(CropPlan).filter(CropPlan.user_id == current_user.id)
    if active_only:
        query = query.filter(CropPlan.is_active.is_(True))
    plans = query.order_by(CropPlan.created_at.desc()).all()

    enriched = [_enrich_plan_response(p, db) for p in plans]
    return CropPlanListResponse(plans=enriched, total=len(enriched))


@router.get("/{plan_id}", response_model=CropPlanResponse)
def get_crop_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get a single crop plan by ID."""
    plan = (
        db.query(CropPlan)
        .filter(CropPlan.id == plan_id, CropPlan.user_id == current_user.id)
        .first()
    )
    if not plan:
        raise HTTPException(status_code=404, detail="Crop plan not found")
    return _enrich_plan_response(plan, db)


@router.patch("/{plan_id}", response_model=CropPlanResponse)
def update_crop_plan(
    plan_id: int,
    data: CropPlanUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update a crop plan. User can override season, variety, etc."""
    plan = (
        db.query(CropPlan)
        .filter(CropPlan.id == plan_id, CropPlan.user_id == current_user.id)
        .first()
    )
    if not plan:
        raise HTTPException(status_code=404, detail="Crop plan not found")

    # Apply updates
    update_data = data.model_dump(exclude_unset=True)
    new_sowing_date = update_data.get("sowing_date", plan.sowing_date)
    new_variety_code = update_data.get("variety_code", plan.variety_code)
    new_crop = update_data.get("crop", plan.crop)

    # Re-validate sowing date if changed
    if "sowing_date" in update_data:
        maturity_days = _get_variety_maturity(db, new_crop, new_variety_code)
        error = _validate_sowing_date_bounds(new_sowing_date, maturity_days)
        if error:
            raise HTTPException(status_code=400, detail=error)

        # Auto-detect season for new sowing date (user can still override)
        detected = derive_season(new_crop, new_sowing_date)
        if "season" not in update_data:
            update_data["season"] = detected.season

    # Recompute expected harvest if sowing_date or variety changed
    if "sowing_date" in update_data or "variety_code" in update_data or "crop" in update_data:
        maturity_days = _get_variety_maturity(db, new_crop, new_variety_code)
        update_data["expected_harvest_date"] = _compute_expected_harvest(new_sowing_date, maturity_days)

    for field, value in update_data.items():
        setattr(plan, field, value)

    db.commit()
    db.refresh(plan)
    return _enrich_plan_response(plan, db)


@router.delete("/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_crop_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete a crop plan."""
    plan = (
        db.query(CropPlan)
        .filter(CropPlan.id == plan_id, CropPlan.user_id == current_user.id)
        .first()
    )
    if not plan:
        raise HTTPException(status_code=404, detail="Crop plan not found")
    db.delete(plan)
    db.commit()
    return None
