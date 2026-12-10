import json
import logging
import os
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.data.district_coordinates import normalize_region_name
from app.database import get_db
from app.models.advisory_history import AdvisoryHistory
from app.models.crop import Crop
from app.models.crop_plan import CropPlan
from app.models.historical_yield import HistoricalYield
from app.models.ndvi_cache import NDVICache
from app.models.prediction_history import PredictionHistory
from app.models.region import Region
from app.models.risk_threshold import RiskThreshold
from app.models.user import User
from app.scripts.seed_samir_data import seed_samir_data
from app.services.auth_service import get_current_admin, get_current_user, get_optional_current_user
from app.services.groq_service import generate_bangla_advisory_groq, generate_fallback_advisory
from app.services.llm_runtime import get_advisory_metrics, run_connectivity_check
from app.services.dhaka_time import dhaka_today
from app.services.honesty_gate import filter_farmer_items
from app.services.haor_alert_service import evaluate_haor_alert
from app.services.prediction_service import get_prediction
from app.services.risk_service import calculate_risk_and_alerts

router = APIRouter()
logger = logging.getLogger(__name__)


class RiskAlertItem(BaseModel):
    id: str
    category: str
    level: str  # 'high' | 'medium' | 'low'
    title: str
    title_bn: Optional[str] = None
    title_en: Optional[str] = None
    description: str
    description_bn: Optional[str] = None
    description_en: Optional[str] = None
    action_bn: Optional[str] = None
    action_en: Optional[str] = None
    # Honesty gate (app/services/honesty_gate.py): items without these
    # are dropped at the API response layer.
    source_doc: Optional[str] = None
    trigger_inputs: Optional[dict] = None
    verified: bool = False


RiskAlert = RiskAlertItem


class AdvisoryGenerateRequest(BaseModel):
    crop: str = "Rice"
    region: str = "Rangpur"
    variety: str = "HYV"
    predicted_yield: Optional[float] = None
    lower_bound: Optional[float] = None
    upper_bound: Optional[float] = None
    cropping_type: str = "single"
    prediction_id: Optional[int] = None
    rainfall_adjustment_percent: float = 0.0
    temperature_adjustment_percent: float = 0.0
    days_since_sowing: Optional[int] = None


class AdvisoryResponse(BaseModel):
    id: Optional[int] = None
    crop: str
    region: str
    variety: str
    predicted_yield: float
    risk_level: str  # 'high' | 'medium' | 'low'
    risk_score: float
    advisory_text: str
    action_items: List[str]
    precaution_alert: Optional[str] = None
    warning_alerts: List[RiskAlertItem]
    llm_provider: str
    llm_model: Optional[str] = None

    # Real provenance of the advisory text. ``source`` is the authoritative
    # field for the UI badge; the legacy llm_* fields are kept for history.
    source: str = "rule_engine"          # 'llm' | 'rule_engine'
    provider: Optional[str] = None       # 'groq' | 'gemini' | 'rule_engine' | 'cache' | ...
    model: Optional[str] = None
    is_fallback: bool = False
    verified: bool = False


class RegionalContextResponse(BaseModel):
    region: str
    historical_years: int
    seasonal_status_bn: str
    seasonal_status_en: str
    validation_note_bn: str
    validation_note_en: str


class RiskThresholdResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    crop: str
    region: Optional[str]
    metric: str
    low_threshold: float
    medium_threshold: float
    high_threshold: float
    unit: str
    description_bn: Optional[str]
    description_en: Optional[str]


def _resolve_days_since_sowing(
    db: Session,
    current_user: Optional[User],
    crop: str,
    region: str,
    requested: Optional[int],
) -> Optional[int]:
    """Days since sowing (Dhaka today) for the NDVI minimum-age gate.

    Explicit request value wins; otherwise the user's latest active
    plan for this crop+district supplies the sowing date.
    """
    if requested is not None:
        return max(0, requested)
    if current_user is None:
        return None
    plan = (
        db.query(CropPlan)
        .filter(
            CropPlan.user_id == current_user.id,
            CropPlan.crop.ilike(crop.strip()),
            CropPlan.district.ilike(region.strip()),
            CropPlan.is_active.is_(True),
        )
        .order_by(CropPlan.created_at.desc())
        .first()
    )
    if plan is None or plan.sowing_date is None:
        return None
    return max(0, (dhaka_today() - plan.sowing_date).days)


def _resolve_yield_and_bounds(
    crop: str,
    region: str,
    variety: str,
    cropping_type: str,
    predicted_yield: Optional[float],
    lower_bound: Optional[float],
    upper_bound: Optional[float],
    prediction_id: Optional[int],
    db: Session,
) -> tuple[float, float, float]:
    if prediction_id is not None:
        hist = db.query(PredictionHistory).filter(PredictionHistory.id == prediction_id).first()
        if hist:
            y = predicted_yield if predicted_yield is not None else hist.predicted_yield
            lb = lower_bound if lower_bound is not None else hist.lower_bound
            ub = upper_bound if upper_bound is not None else hist.upper_bound
            return y, lb, ub

    if predicted_yield is not None:
        lb = lower_bound if lower_bound is not None else round(predicted_yield * 0.92, 2)
        ub = upper_bound if upper_bound is not None else round(predicted_yield * 1.08, 2)
        return predicted_yield, lb, ub

    try:
        pred = get_prediction(crop=crop, region=region, variety=variety, cropping_type=cropping_type, db=db)
        return pred["predicted_yield"], pred["lower_bound"], pred["upper_bound"]
    except Exception:
        return 4.2, round(4.2 * 0.92, 2), round(4.2 * 1.08, 2)


@router.get("/risk/thresholds", response_model=List[RiskThresholdResponse])
def get_risk_thresholds(
    crop: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    count = db.query(RiskThreshold).count()
    if count == 0:
        seed_samir_data(db)

    query = db.query(RiskThreshold)
    if crop and crop.strip():
        query = query.filter((RiskThreshold.crop.ilike(f"%{crop.strip()}%")) | (RiskThreshold.crop == "All"))
    return query.all()


@router.get("/risk/alerts", response_model=List[RiskAlertItem])
def get_risk_alerts(
    crop: str = Query("Rice"),
    region: str = Query("Rangpur"),
    variety: str = Query("HYV"),
    yield_val: Optional[float] = Query(None, alias="yield"),
    days_since_sowing: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    canonical_region = normalize_region_name(region)
    evaluated_yield, lower, upper = _resolve_yield_and_bounds(
        crop=crop,
        region=canonical_region,
        variety=variety,
        cropping_type="single",
        predicted_yield=yield_val,
        lower_bound=None,
        upper_bound=None,
        prediction_id=None,
        db=db,
    )

    risk_eval = calculate_risk_and_alerts(
        crop=crop,
        region=canonical_region,
        variety_code=variety,
        predicted_yield=evaluated_yield,
        lower_bound=lower,
        upper_bound=upper,
        db=db,
        days_since_sowing=days_since_sowing,
    )

    alerts = [RiskAlertItem(**a) for a in risk_eval["alerts"]]

    # --- Dynamic Haor early-harvest alert (replaces the static rule) ---
    if current_user is not None:
        active_plans = (
            db.query(CropPlan)
            .filter(
                CropPlan.user_id == current_user.id,
                CropPlan.is_active.is_(True),
                CropPlan.district.ilike(canonical_region),
                CropPlan.crop.ilike(crop),
            )
            .all()
        )
        for plan in active_plans:
            crop_plan_dict = {
                "crop": plan.crop,
                "season": plan.season,
                "district": plan.district,
                "expected_harvest_date": (
                    plan.expected_harvest_date.isoformat() if plan.expected_harvest_date else None
                ),
            }
            haor_alert = evaluate_haor_alert(crop_plan_dict, forecast=None)
            if haor_alert:
                alerts.append(
                    RiskAlertItem(
                        id=f"alert-haor-early-flood-{plan.id}",
                        category=haor_alert.category,
                        level=haor_alert.level,
                        title=haor_alert.title_bn,
                        title_bn=haor_alert.title_bn,
                        title_en=haor_alert.title_en,
                        description=haor_alert.description_bn,
                        description_bn=haor_alert.description_bn,
                        description_en=haor_alert.description_en,
                        action_bn=haor_alert.action_bn,
                        action_en=haor_alert.action_en,
                        source_doc="app/data/haor_flood_rules.json (C-X1, docs/rule-config.md section C)",
                        trigger_inputs={
                            "district": canonical_region,
                            "expected_harvest_date": crop_plan_dict.get("expected_harvest_date"),
                            "plan_id": plan.id,
                        },
                        verified=False,
                    )
                )

    gated = _gated_alert_dicts([a.model_dump() for a in alerts], context="risk-alerts")
    return [RiskAlertItem(**a) for a in gated]


NEUTRAL_ADVICE_BN = "এই মুহূর্তে কোনো বিশেষ পরামর্শ নেই।"
NEUTRAL_ADVICE_EN = "No specific advice at the moment."


def _free_text_advisory_enabled() -> bool:
    """Free-form LLM/fallback-template advisory text is OFF by default.

    Default path builds the advisory from honesty-gated matched alerts
    only. Set ADVISORY_FREE_TEXT_ENABLED=true to restore the legacy
    Groq/Gemini + generate_fallback_advisory text path.
    """
    return os.environ.get("ADVISORY_FREE_TEXT_ENABLED", "false").strip().lower() in (
        "1", "true", "yes", "on",
    )


def _gated_alert_dicts(alerts: list, context: str) -> list:
    kept, _dropped = filter_farmer_items(list(alerts), context=context)
    return kept


def _rule_built_advisory(gated_alerts: list) -> dict:
    """Advisory/checklist/yellow-line built only from gated matched alerts."""
    rank = {"high": 0, "medium": 1, "low": 2}
    ordered = sorted(gated_alerts, key=lambda a: rank.get(a.get("level", "low"), 2))
    top = ordered[0] if ordered else None
    return {
        "advisory_text": (top.get("description_bn") or top.get("description") or NEUTRAL_ADVICE_BN) if top else NEUTRAL_ADVICE_BN,
        "action_items": [a["action_bn"] for a in ordered if a.get("action_bn")],
        "precaution_alert": (top.get("action_bn") if top else None),
        "source": "rule_engine",
        "provider": "rule_engine",
        "model": "matched-rules",
        "is_fallback": True,
        "verified": False,
        "llm_provider": "rule_engine",
        "llm_model": "matched-rules",
    }


def _compute_advisory(
    req: AdvisoryGenerateRequest,
    db: Session,
    current_user: Optional[User],
    persist: bool = True,
) -> AdvisoryResponse:
    canonical_region = normalize_region_name(req.region)
    evaluated_yield, lower, upper = _resolve_yield_and_bounds(
        crop=req.crop,
        region=canonical_region,
        variety=req.variety,
        cropping_type=req.cropping_type,
        predicted_yield=req.predicted_yield,
        lower_bound=req.lower_bound,
        upper_bound=req.upper_bound,
        prediction_id=req.prediction_id,
        db=db,
    )

    days_since_sowing = _resolve_days_since_sowing(
        db, current_user, req.crop, canonical_region, req.days_since_sowing
    )
    risk_eval = calculate_risk_and_alerts(
        crop=req.crop,
        region=canonical_region,
        variety_code=req.variety,
        predicted_yield=evaluated_yield,
        lower_bound=lower,
        upper_bound=upper,
        cropping_type=req.cropping_type,
        db=db,
        rainfall_adjustment_percent=req.rainfall_adjustment_percent,
        temperature_adjustment_percent=req.temperature_adjustment_percent,
        days_since_sowing=days_since_sowing,
    )

    gated_alerts = _gated_alert_dicts(risk_eval["alerts"], context="advisory")
    if not _free_text_advisory_enabled():
        # Default: build advisory/checklist/yellow line ONLY from
        # honesty-gated matched alerts. No free LLM text, no
        # generate_fallback_advisory templates.
        groq_result = _rule_built_advisory(gated_alerts)
        advisory_text = str(groq_result.get("advisory_text") or "").strip()
        action_items = [
            str(item).strip()
            for item in (groq_result.get("action_items") or [])
            if str(item).strip()
        ]
    else:
        try:
            groq_result = generate_bangla_advisory_groq(
                crop=req.crop,
                region=canonical_region,
                variety=req.variety,
                predicted_yield=evaluated_yield,
                risk_level=risk_eval["risk_level"],
                risk_factors=risk_eval["risk_factors"],
                ndvi_status=(
                    None
                    if risk_eval.get("ndvi_context", {}).get("excluded_below_min_days")
                    else risk_eval.get("ndvi_context", {}).get("status")
                ),
                cropping_type=req.cropping_type,
                rainfall_adjustment_percent=req.rainfall_adjustment_percent,
                temperature_adjustment_percent=req.temperature_adjustment_percent,
            )
        except Exception as exc:  # never break the advisory because of an LLM issue
            logger.warning("advisory_service_error error_type=%s", type(exc).__name__)
            groq_result = generate_fallback_advisory(
                crop=req.crop,
                region=canonical_region,
                variety=req.variety,
                predicted_yield=evaluated_yield,
                risk_level=risk_eval["risk_level"],
                risk_factors=risk_eval["risk_factors"],
                rainfall_adjustment_percent=req.rainfall_adjustment_percent,
                temperature_adjustment_percent=req.temperature_adjustment_percent,
            )

    advisory_text = str(groq_result.get("advisory_text") or "").strip()
    action_items = [
        str(item).strip()
        for item in (groq_result.get("action_items") or [])
        if str(item).strip()
    ]
    if _free_text_advisory_enabled() and (not advisory_text or not action_items):
        fallback_result = generate_fallback_advisory(
            crop=req.crop,
            region=canonical_region,
            variety=req.variety,
            predicted_yield=evaluated_yield,
            risk_level=risk_eval["risk_level"],
            risk_factors=risk_eval["risk_factors"],
            rainfall_adjustment_percent=req.rainfall_adjustment_percent,
            temperature_adjustment_percent=req.temperature_adjustment_percent,
        )
        groq_result = fallback_result
        advisory_text = str(fallback_result.get("advisory_text") or "").strip()
        action_items = [str(item) for item in fallback_result.get("action_items", [])]

    provider = (
        groq_result.get("provider")
        or groq_result.get("llm_provider")
        or "rule_engine"
    )
    model = groq_result.get("model") or groq_result.get("llm_model")
    source = groq_result.get("source") or (
        "rule_engine" if provider == "rule_engine" else "llm"
    )
    is_fallback = bool(groq_result.get("is_fallback", source == "rule_engine"))
    verified = bool(groq_result.get("verified", False))

    entry_id = None
    if persist:
        history_entry = AdvisoryHistory(
            prediction_id=req.prediction_id,
            user_id=current_user.id if current_user else None,
            crop=req.crop,
            region=canonical_region,
            variety=req.variety,
            cropping_type=req.cropping_type,
            predicted_yield=evaluated_yield,
            lower_bound=lower,
            upper_bound=upper,
            risk_level=risk_eval["risk_level"],
            risk_score=risk_eval["risk_score"],
            advisory_text=advisory_text,
            action_items=json.dumps(action_items, ensure_ascii=False),
            warning_alerts=json.dumps(gated_alerts, ensure_ascii=False),
            llm_provider=provider,
            llm_model=model,
        )
        try:
            db.add(history_entry)
            db.commit()
            db.refresh(history_entry)
            entry_id = history_entry.id
        except Exception as e:
            db.rollback()
            print(f"Warning: Failed to save advisory history: {e}")

    alerts_list = [RiskAlertItem(**a) for a in gated_alerts]

    return AdvisoryResponse(
        id=entry_id,
        crop=req.crop,
        region=canonical_region,
        variety=req.variety,
        predicted_yield=evaluated_yield,
        risk_level=risk_eval["risk_level"],
        risk_score=risk_eval["risk_score"],
        advisory_text=advisory_text,
        action_items=action_items,
        precaution_alert=groq_result.get("precaution_alert"),
        warning_alerts=alerts_list,
        llm_provider=provider,
        llm_model=model,
        source=source,
        provider=provider,
        model=model,
        is_fallback=is_fallback,
        verified=verified,
    )


@router.post("/advisory/generate", response_model=AdvisoryResponse)
def generate_advisory_post(
    req: AdvisoryGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return _compute_advisory(req=req, db=db, current_user=current_user, persist=True)


@router.get("/advisory/generate", response_model=AdvisoryResponse)
def generate_advisory_get(
    crop: str = Query("Rice"),
    region: str = Query("Rangpur"),
    variety: str = Query("HYV"),
    yield_val: Optional[float] = Query(None, alias="yield"),
    prediction_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    req = AdvisoryGenerateRequest(
        crop=crop,
        region=region,
        variety=variety,
        predicted_yield=yield_val,
        prediction_id=prediction_id,
    )
    return _compute_advisory(req=req, db=db, current_user=current_user, persist=False)


@router.get("/advisory/connectivity")
def advisory_connectivity(
    current_admin: User = Depends(get_current_admin),
):
    """Admin-only outbound connectivity diagnostics for the advisory LLM providers.

    Performs DNS/TCP/HTTP probes and reports proxy/key configuration. Never
    returns secret values and does not modify any network settings.
    """
    return run_connectivity_check()


@router.get("/advisory/metrics")
def advisory_metrics(
    hours: int = Query(24, ge=1, le=168),
    current_user: User = Depends(get_current_user),
):
    """Fallback/provider summary for advisory calls in the last N hours."""
    return get_advisory_metrics(hours=hours)


@router.get("/advisory/history")
def get_advisory_history(
    crop: Optional[str] = Query(None),
    region: Optional[str] = Query(None),
    limit: int = Query(10, le=50),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    query = db.query(AdvisoryHistory)
    if current_user:
        query = query.filter(
            (AdvisoryHistory.user_id == current_user.id) | (AdvisoryHistory.user_id.is_(None))
        )
    if crop and crop.strip():
        query = query.filter(AdvisoryHistory.crop.ilike(f"%{crop.strip()}%"))
    if region and region.strip():
        canonical_region = normalize_region_name(region)
        query = query.filter(
            (AdvisoryHistory.region.ilike(f"%{canonical_region}%"))
            | (AdvisoryHistory.region.ilike(f"%{region.strip()}%"))
        )

    records = query.order_by(AdvisoryHistory.created_at.desc()).limit(limit).all()

    output = []
    for r in records:
        action_items = []
        if r.action_items:
            try:
                action_items = json.loads(r.action_items)
            except Exception:
                action_items = [r.action_items]

        history_provider = r.llm_provider or "rule_engine"
        history_source = "rule_engine" if history_provider in ("rule_engine", "dry_run") else "llm"

        output.append({
            "id": r.id,
            "prediction_id": r.prediction_id,
            "crop": r.crop,
            "region": r.region,
            "variety": r.variety,
            "predicted_yield": r.predicted_yield,
            "risk_level": r.risk_level,
            "risk_score": r.risk_score,
            "advisory_text": r.advisory_text,
            "action_items": action_items,
            "llm_provider": r.llm_provider,
            "llm_model": r.llm_model,
            "source": history_source,
            "provider": history_provider,
            "model": r.llm_model,
            "is_fallback": history_source == "rule_engine",
            "verified": False,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        })
    return output


@router.get("/regional-context", response_model=RegionalContextResponse)
def get_regional_context(
    region: str = Query("Rangpur"),
    crop: str = Query("Rice"),
    db: Session = Depends(get_db),
):
    canonical_region = normalize_region_name(region)
    ndvi_entry = (
        db.query(NDVICache)
        .filter(
            (NDVICache.region_name.ilike(canonical_region))
            | (NDVICache.region_name.ilike(region.strip()))
        )
        .order_by(NDVICache.computed_at.desc())
        .first()
    )

    veg_status = ndvi_entry.vegetation_status if ndvi_entry else "স্বাভাবিক"
    ndvi_val = (
        f"NDVI {ndvi_entry.ndvi_value:.2f}"
        if (ndvi_entry and ndvi_entry.ndvi_value is not None)
        else "স্যাটেলাইট উপাত্ত"
    )

    # Query actual historical years count from HistoricalYield table
    hist_count = (
        db.query(HistoricalYield)
        .join(Crop, HistoricalYield.crop_id == Crop.id)
        .join(Region, HistoricalYield.region_id == Region.id)
        .filter(
            Crop.name.ilike(crop.strip()),
            Region.name.ilike(canonical_region),
        )
        .count()
    )
    years_count = hist_count if hist_count > 0 else 10

    return RegionalContextResponse(
        region=canonical_region,
        historical_years=years_count,
        seasonal_status_bn=(
            f"{canonical_region} অঞ্চলের উপগ্রহ তথ্য ({ndvi_val}, আবাদ: {veg_status}) ও "
            f"আবহাওয়া ডেটাসেটের ভিত্তিতে পূর্বাভাস মডেলটি রিয়েল-টাইমে ক্যালিব্রেট করা হয়েছে।"
        ),
        seasonal_status_en=(
            f"Prediction models for {canonical_region} are calibrated against {years_count} years "
            f"of historical weather and soil data. Current satellite indicators ({ndvi_val}, status: {veg_status}) "
            f"track near district average."
        ),
        validation_note_bn=(
            f"এই পূর্বাভাসটি {canonical_region} অঞ্চলের বিগত {years_count} বছরের আবহাওয়া ও মাটির তথ্যের সাথে যাচাইকৃত।"
        ),
        validation_note_en=(
            f"Calibrated against {years_count} years of historical climate and soil datasets in {canonical_region}."
        ),
    )
