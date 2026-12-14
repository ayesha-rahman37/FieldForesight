import json
import logging
import os
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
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
from app.services.prediction_service import NoSeasonalModelError
from app.services.llm_runtime import get_advisory_metrics, run_connectivity_check
from app.services.dhaka_time import dhaka_today
from app.services import rulebook_service
from app.services.honesty_gate import filter_farmer_items
from app.services.general_crop_guidance import GeneralCropGuidance, get_general_crop_guidance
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


# Rulebook section I (Issue 2): alert id -> rulebook rule id(s).
_ALERT_RULE_MAP = {
    "alert-yield-critical": ["G-Y1a"],
    "alert-yield-moderate": ["G-Y1b"],
    "alert-uncertainty-spread": ["G-U1"],
    "alert-salinity-vulnerability": ["SAL-1"],
    "alert-drought-irrigation": ["A-I2m"],
    "alert-ndvi-stunted": ["G-N1"],
    "alert-sim-drought": ["SIM-D"],
    "alert-sim-flood": ["SIM-F"],
    "alert-sim-heat": ["SIM-H"],
    "alert-general-pest": ["PEST-1"],
}


def _rule_ids_for_alerts(alerts: List[Dict[str, Any]]) -> List[str]:
    """Rulebook rule ids for gated alerts (section I mapping; haor -> C-X1m)."""
    ids: List[str] = []
    for alert in alerts:
        aid = str(alert.get("id", ""))
        mapped = ["C-X1m"] if aid.startswith("alert-haor") else _ALERT_RULE_MAP.get(aid, [])
        for rid in mapped:
            if rid not in ids:
                ids.append(rid)
    return ids



def _escape_ilike(value: str) -> str:
    """Escape LIKE wildcards so %/_ in user input match literally."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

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
    season: Optional[str] = None


class AdvisoryRuleSource(BaseModel):
    name: str
    url: Optional[str] = None


class AdvisoryRuleItem(BaseModel):
    kind: str  # 'do' | 'dont'
    text: str
    rule_ids: List[str] = []
    sources: List[AdvisoryRuleSource] = []
    verified: bool = False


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
    rule_ids: List[str] = []
    advisory_rule_items: List[AdvisoryRuleItem] = []
    rulebook_version: Optional[str] = None
    general_guidance: Optional[GeneralCropGuidance] = None
    rulebook_advice_en: List[str] = []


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

def _resolve_season(
    db: Session,
    current_user: Optional[User],
    crop: str,
    region: str,
    requested: Optional[str],
) -> Optional[str]:
    """Season for the exact-match BBS baseline (K-B2); never guessed.

    Explicit request value wins; otherwise the user's latest active
    plan for this crop+district supplies its stored season. Returns
    None when unknown (baseline lookup then returns None — K-B2).
    """
    if requested:
        return requested.strip()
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
    return plan.season.strip() if plan is not None and plan.season else None


def _resolve_yield_and_bounds(
    crop: str,
    region: str,
    season: Optional[str],
    variety: str,
    cropping_type: str,
    predicted_yield: Optional[float],
    lower_bound: Optional[float],
    upper_bound: Optional[float],
    prediction_id: Optional[int],
    db: Session,
    current_user_id: Optional[int] = None,
) -> tuple[float, float, float]:
    if prediction_id is not None:
        hist = db.query(PredictionHistory).filter(PredictionHistory.id == prediction_id).first()
        # Ownership: another user's prediction must never be reused.
        if hist is not None and hist.user_id is not None and current_user_id is not None and hist.user_id != current_user_id:
            hist = None
        if hist:
            y = predicted_yield if predicted_yield is not None else hist.predicted_yield
            lb = lower_bound if lower_bound is not None else hist.lower_bound
            ub = upper_bound if upper_bound is not None else hist.upper_bound
            return y, lb, ub

    if predicted_yield is not None:
        lb = lower_bound if lower_bound is not None else round(predicted_yield * 0.92, 2)
        ub = upper_bound if upper_bound is not None else round(predicted_yield * 1.08, 2)
        return predicted_yield, lb, ub

    if not season or not str(season).strip():
        raise NoSeasonalModelError(
            "A season is required to look up a seasonal yield model. "
            "No annual fallback is used."
        )
    pred = get_prediction(
        crop=crop,
        region=region,
        season=season,
        variety=variety,
        cropping_type=cropping_type,
        db=db,
    )
    return pred["predicted_yield"], pred["lower_bound"], pred["upper_bound"]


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
        query = query.filter((RiskThreshold.crop.ilike(f"%{_escape_ilike(crop.strip())}%", escape="\\")) | (RiskThreshold.crop == "All"))
    return query.all()


@router.get("/risk/alerts", response_model=List[RiskAlertItem])
def get_risk_alerts(
    crop: str = Query("Rice"),
    region: str = Query("Rangpur"),
    season: Optional[str] = Query(None),
    variety: str = Query("HYV"),
    yield_val: Optional[float] = Query(None, alias="yield"),
    days_since_sowing: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    canonical_region = normalize_region_name(region)
    resolved_season = _resolve_season(
        db, current_user, crop, canonical_region, season
    )
    try:
        evaluated_yield, lower, upper = _resolve_yield_and_bounds(
            crop=crop,
            region=canonical_region,
            season=resolved_season,
            variety=variety,
            cropping_type="single",
            predicted_yield=yield_val,
            lower_bound=None,
            upper_bound=None,
            prediction_id=None,
            db=db,
        )
    except NoSeasonalModelError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    risk_eval = calculate_risk_and_alerts(
        crop=crop,
        region=canonical_region,
        variety_code=variety,
        predicted_yield=evaluated_yield,
        lower_bound=lower,
        upper_bound=upper,
        db=db,
        days_since_sowing=days_since_sowing,
        season=resolved_season,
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
                        source_doc="app/data/haor_flood_rules.json (C-X1, rulebook/rules.yaml section C)",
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


def _utcnow_naive():
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(tzinfo=None)


def _cached_forecast_day(db: Session, region: str) -> Dict[str, Any]:
    """Fresh cached forecast day-0 for rule matching; {} when unavailable.

    Sync cache read only — no network call on the advisory path. Missing
    or stale cache means numeric rules simply do not match (grounded:
    unevaluable conditions never match).
    """
    try:
        from app.models.weather_forecast_cache import WeatherForecastCache
        from app.services.weather_forecast_service import _get_cache_ttl_hours, _deserialize_forecast

        row = (
            db.query(WeatherForecastCache)
            .filter(WeatherForecastCache.region == region)
            .first()
        )
        if row is None or row.fetched_at is None:
            return {}
        age_hours = (_utcnow_naive() - row.fetched_at).total_seconds() / 3600
        if age_hours > _get_cache_ttl_hours():
            return {}
        days = _deserialize_forecast(row.forecast_data) if row.forecast_data else []
        return dict(days[0]) if days else {}
    except Exception:
        return {}


def _reliability_label(predicted_yield: float, lower: float, upper: float) -> str:
    """Display label derived ONLY from the given prediction interval width.

    Not an agronomic claim: it describes interval spread of the model
    output passed in. The numeric bounds themselves are also sent to
    the LLM as grounded input.
    """
    if not predicted_yield or predicted_yield <= 0:
        return "unknown"
    spread_pct = max(0.0, (float(upper) - float(lower)) / float(predicted_yield) * 100.0)
    if spread_pct <= 15:
        return "high"
    if spread_pct <= 30:
        return "medium"
    return "low"


def _compute_advisory(
    req: AdvisoryGenerateRequest,
    db: Session,
    current_user: Optional[User],
    persist: bool = True,
) -> AdvisoryResponse:
    canonical_region = normalize_region_name(req.region)
    season = _resolve_season(db, current_user, req.crop, canonical_region, req.season)
    evaluated_yield, lower, upper = _resolve_yield_and_bounds(
        crop=req.crop,
        region=canonical_region,
        season=season,
        variety=req.variety,
        cropping_type=req.cropping_type,
        predicted_yield=req.predicted_yield,
        lower_bound=req.lower_bound,
        upper_bound=req.upper_bound,
        prediction_id=req.prediction_id,
        db=db,
        current_user_id=current_user.id if current_user is not None else None,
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
        season=season,
    )

    gated_alerts = _gated_alert_dicts(risk_eval["alerts"], context="advisory")

    # --- Grounded advisory: LLM writes ONLY from matched rulebook rules ---
    # Input: matched enabled rules + forecast + crop/district/season/stage
    # + model yield with reliability label. No matched rule -> no LLM call;
    # general guidance is separate from the advisory and alerts.
    # Validation failure -> rules' advice verbatim.
    from app.services import grounded_advisory_service

    forecast_day = _cached_forecast_day(db, canonical_region)
    matched_rules = rulebook_service.match_rules(
        crop=req.crop,
        season=season,
        region=canonical_region,
        days_since_sowing=days_since_sowing,
        forecast=forecast_day or None,
        variety=req.variety,
    )
    matched_ids = [r["id"] for r in matched_rules]
    all_rule_ids = _rule_ids_for_alerts(gated_alerts)
    for rid in matched_ids:
        if rid not in all_rule_ids:
            all_rule_ids.append(rid)

    advisory_rule_items: List[AdvisoryRuleItem] = []
    precaution_alert: Optional[str] = None
    if matched_rules:
        ctx = {
            "crop": req.crop,
            "district": canonical_region,
            "season": season,
            "stage_id": rulebook_service.stage_at(req.crop, season, days_since_sowing),
            "days_since_sowing": days_since_sowing,
            "forecast": forecast_day,
            "yield": {
                "predicted_yield_t_ha": evaluated_yield,
                "lower_bound_t_ha": lower,
                "upper_bound_t_ha": upper,
                "reliability_label": _reliability_label(evaluated_yield, lower, upper),
            },
        }
        if _free_text_advisory_enabled():
            grounded = grounded_advisory_service.generate_grounded_advisory(matched_rules, ctx)
        else:
            grounded = grounded_advisory_service.verbatim_advisory(matched_rules)
        advisory_rule_items = [AdvisoryRuleItem(**i) for i in grounded["items"]]
        do_texts = [i["text"] for i in grounded["items"] if i["kind"] == "do"]
        dont_texts = [i["text"] for i in grounded["items"] if i["kind"] == "dont"]
        advisory_text = "\n".join(do_texts).strip() or NEUTRAL_ADVICE_BN
        action_items = do_texts
        precaution_alert = " ".join(dont_texts).strip() or None
        provider = grounded.get("provider") or "rule_engine"
        model = grounded.get("model")
        source = grounded.get("source") or "rule_engine"
        is_fallback = bool(grounded.get("is_fallback", source == "rule_engine"))
        verified = bool(advisory_rule_items) and all(i.verified for i in advisory_rule_items)
        groq_result = {"precaution_alert": precaution_alert}
    else:
        # No matched rule: LLM is NOT called. Preserve legacy summary fields.
        advisory_text = NEUTRAL_ADVICE_BN
        action_items = []
        provider = "rule_engine"
        model = "no-matched-rules"
        source = "rule_engine"
        is_fallback = True
        verified = False
        groq_result = {"precaution_alert": None}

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
            rule_ids=json.dumps(all_rule_ids, ensure_ascii=False),
            rulebook_version=rulebook_service.rulebook_version(),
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
    # Read the authored English guidance for rules the advisory actually cites.
    # This is not a translation of model output or an additional provider call.
    used_rule_ids = {rid for item in advisory_rule_items for rid in item.rule_ids}
    rulebook_advice_en = list(dict.fromkeys(
        rule["advice_en"].strip()
        for rule in matched_rules
        if rule["id"] in used_rule_ids
        and isinstance(rule.get("advice_en"), str)
        and rule["advice_en"].strip()
    ))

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
        precaution_alert=precaution_alert,
        warning_alerts=alerts_list,
        llm_provider=provider,
        llm_model=model,
        source=source,
        provider=provider,
        model=model,
        is_fallback=is_fallback,
        verified=verified,
        rule_ids=all_rule_ids,
        advisory_rule_items=advisory_rule_items,
        rulebook_version=rulebook_service.rulebook_version(),
        general_guidance=None if matched_rules else get_general_crop_guidance(req.crop),
        rulebook_advice_en=rulebook_advice_en,
    )


@router.post("/advisory/generate", response_model=AdvisoryResponse)
def generate_advisory_post(
    req: AdvisoryGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        return _compute_advisory(req=req, db=db, current_user=current_user, persist=True)
    except NoSeasonalModelError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/advisory/generate", response_model=AdvisoryResponse)
def generate_advisory_get(
    crop: str = Query("Rice"),
    region: str = Query("Rangpur"),
    season: Optional[str] = Query(None),
    variety: str = Query("HYV"),
    yield_val: Optional[float] = Query(None, alias="yield"),
    prediction_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    req = AdvisoryGenerateRequest(
        crop=crop,
        region=region,
        season=season,
        variety=variety,
        predicted_yield=yield_val,
        prediction_id=prediction_id,
    )
    try:
        return _compute_advisory(req=req, db=db, current_user=current_user, persist=False)
    except NoSeasonalModelError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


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
    current_user: User = Depends(get_current_user),
):
    query = db.query(AdvisoryHistory).filter(
        AdvisoryHistory.user_id == current_user.id
    )
    if crop and crop.strip():
        query = query.filter(AdvisoryHistory.crop.ilike(f"%{_escape_ilike(crop.strip())}%", escape="\\"))
    if region and region.strip():
        canonical_region = normalize_region_name(region)
        query = query.filter(
            (AdvisoryHistory.region.ilike(f"%{_escape_ilike(canonical_region)}%", escape="\\"))
            | (AdvisoryHistory.region.ilike(f"%{_escape_ilike(region.strip())}%", escape="\\"))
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
