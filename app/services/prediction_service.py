import os
from datetime import datetime, timedelta, timezone
import joblib
from sqlalchemy.orm import Session

from app.data.district_coordinates import normalize_region_name
from app.models.crop import Crop
from app.models.forecast_cache import ForecastCache
from app.models.historical_yield import HistoricalYield
from app.models.model_metadata import ModelMetadata
from app.models.region import Region
from app.services.adjustment_rules import apply_adjustments
from app.services.forecast_catalog import forecast_catalog
from app.services.seasonal_dataset import DATASET_VERSION, validate_crop_season


class NoSeasonalModelError(ValueError):
    """Raised when a crop/region/season has no trained seasonal model.

    This is deliberately an error, not a fallback: the old annual
    prediction must never be served.
    """


# Crop-specific agronomic climate sensitivity coefficients
# (rainfall_linear_per_10pct, temp_linear_per_1degC, heat_stress_penalty_per_degC_above_1)
CROP_CLIMATE_SENSITIVITY = {
    "Rice": (0.032, -0.022, -0.015),
    "Wheat": (0.018, -0.042, -0.025),
    "Maize": (0.024, -0.028, -0.018),
    "Potato": (0.020, -0.038, -0.022),
    "Jute": (0.035, 0.012, -0.014),
    "Mustard": (0.016, -0.034, -0.020),
    "Lentil": (0.015, -0.030, -0.018),
}


def _utcnow_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_latest_model_metadata(
    db: Session,
    crop: str,
    region: str,
    season: str,
):
    """Return the current v2 seasonal metadata row, never an annual row."""
    clean_crop = crop.strip()
    canonical_region = normalize_region_name(region)
    clean_season = season.strip()
    return (
        db.query(ModelMetadata)
        .filter(
            ModelMetadata.crop.ilike(clean_crop),
            (ModelMetadata.region.ilike(canonical_region))
            | (ModelMetadata.region.ilike(region.strip())),
            ModelMetadata.season.ilike(clean_season),
            ModelMetadata.dataset_version == DATASET_VERSION,
        )
        .order_by(ModelMetadata.trained_at.desc())
        .first()
    )


def _get_default_future_rainfall(
    db: Session, crop: str, region: str, season: str
) -> float | None:
    clean_crop = crop.strip()
    canonical_region = normalize_region_name(region)
    records = (
        db.query(HistoricalYield.rainfall)
        .join(Crop, HistoricalYield.crop_id == Crop.id)
        .join(Region, HistoricalYield.region_id == Region.id)
        .filter(
            Crop.name.ilike(clean_crop),
            Region.name.ilike(canonical_region),
            HistoricalYield.season.ilike(season.strip()),
            HistoricalYield.rainfall.isnot(None),
        )
        .order_by(HistoricalYield.year.desc())
        .limit(3)
        .all()
    )
    if records:
        vals = [float(r[0]) for r in records if r[0] is not None]
        if vals:
            return sum(vals) / len(vals)
    return None


def _compute_climate_multiplier(
    crop: str,
    rainfall_adjustment_percent: float,
    temperature_adjustment_percent: float,
    prophet_has_rainfall_regressor: bool = False,
) -> float:
    """
    Computes agronomic yield multiplier for rainfall (% change) and temperature shift
    (where temperature_adjustment_percent = temp_shift_celsius * 10).
    """
    rain_sens, temp_sens, heat_penalty = CROP_CLIMATE_SENSITIVITY.get(
        crop, (0.025, -0.025, -0.018)
    )
    temp_shift_c = temperature_adjustment_percent / 10.0

    # If the model already applied its learned linear rainfall regressor, apply only non-linear flood/drought stress
    if prophet_has_rainfall_regressor:
        rain_effect = (rainfall_adjustment_percent / 10.0) * (rain_sens * 0.45)
    else:
        rain_effect = (rainfall_adjustment_percent / 10.0) * rain_sens

    # Extreme drought (< -25%) or waterlogging (> +30%) quadratic penalty
    if rainfall_adjustment_percent < -25.0:
        excess_drought = abs(rainfall_adjustment_percent + 25.0) / 10.0
        rain_effect -= 0.018 * (excess_drought ** 1.35)
    elif rainfall_adjustment_percent > 30.0:
        excess_flood = (rainfall_adjustment_percent - 30.0) / 10.0
        rain_effect -= 0.022 * (excess_flood ** 1.35)

    # Temperature shift effect
    temp_effect = temp_shift_c * temp_sens
    if abs(temp_shift_c) > 1.5:
        temp_effect += (abs(temp_shift_c) - 1.5) * heat_penalty

    return max(0.35, 1.0 + rain_effect + temp_effect)


def get_prediction(
    crop: str,
    region: str,
    season: str,
    variety: str = "HYV",
    cropping_type: str = "single",
    db: Session | None = None,
    rainfall_adjustment_percent: float = 0.0,
    temperature_adjustment_percent: float = 0.0,
):
    """Predict yield from the trained seasonal model only.

    ``season`` is mandatory. A missing or unknown crop/season pair raises
    ``ValueError``; a valid pair without a trained model raises
    ``NoSeasonalModelError``. There is no annual or regional fallback.
    """
    if db is None:
        raise ValueError("Database session is required for prediction.")
    if not season or not str(season).strip():
        raise ValueError("Season is required for a seasonal yield prediction.")

    clean_crop, clean_season = validate_crop_season(crop, season)
    canonical_region = normalize_region_name(region)
    clean_variety = (variety or "HYV").strip()
    clean_cropping = (cropping_type or "single").strip().lower()
    is_simulated = (
        abs(rainfall_adjustment_percent) > 1e-4
        or abs(temperature_adjustment_percent) > 1e-4
    )

    with forecast_catalog(db) as model_db:
        metadata = get_latest_model_metadata(
            model_db, clean_crop, canonical_region, clean_season
        )
    if metadata is None:
        raise NoSeasonalModelError(
            f"No seasonal model is available for {clean_crop} in "
            f"{canonical_region} during {clean_season}. "
            "No annual fallback is used."
        )

    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    active_model_version = metadata.model_version

    if not is_simulated:
        ttl_cutoff = _utcnow_naive() - timedelta(days=1)
        cached = (
            db.query(ForecastCache)
            .filter(
                ForecastCache.crop.ilike(clean_crop),
                ForecastCache.region.ilike(canonical_region),
                ForecastCache.variety.ilike(clean_variety),
                ForecastCache.cropping_type.ilike(clean_cropping),
                ForecastCache.model_version == active_model_version,
                ForecastCache.created_at >= ttl_cutoff,
            )
            .order_by(ForecastCache.created_at.desc())
            .first()
        )

        if cached:
            return {
                "predicted_yield": cached.predicted_yield,
                "lower_bound": cached.lower_bound,
                "upper_bound": cached.upper_bound,
                "message": (
                    f"Cached seasonal yield prediction returned for "
                    f"{clean_crop} in {canonical_region} ({clean_season})."
                ),
                "season": clean_season,
                "model_version": active_model_version,
                "dataset_version": DATASET_VERSION,
                "training_records": metadata.training_records,
                "cache_hit": True,
            }

    model_path = os.path.normpath(
        os.path.join(repo_root, metadata.model_path.lstrip("/\\"))
    )

    # Pickle containment (#21): joblib.load executes code, so a model path
    # must resolve inside the trusted models directory and nowhere else.
    _models_root = os.path.realpath(os.path.join(repo_root, "app", "data", "models"))
    if os.path.commonpath([_models_root, os.path.realpath(model_path)]) != _models_root:
        print(f"WARNING: refusing model path outside trusted models dir: {model_path}")
        raise NoSeasonalModelError(
            f"Seasonal model for {clean_crop} in {canonical_region} "
            f"({clean_season}) is not loadable."
        )

    if not os.path.exists(model_path):
        raise NoSeasonalModelError(
            f"Seasonal model for {clean_crop} in {canonical_region} "
            f"({clean_season}) is missing. Retrain the seasonal models."
        )

    has_rainfall_reg = False
    try:
        model = joblib.load(model_path)
        future = model.make_future_dataframe(periods=1, freq="YS")
        extra_regressors = getattr(model, "extra_regressors", {}) or {}
        if "rainfall" in extra_regressors:
            has_rainfall_reg = True
            with forecast_catalog(db) as model_db:
                base_rain = _get_default_future_rainfall(
                    model_db, clean_crop, canonical_region, clean_season
                )
            if base_rain is None:
                raise NoSeasonalModelError(
                    f"Seasonal model for {clean_crop} in {canonical_region} "
                    f"({clean_season}) requires rainfall history that is missing."
                )
            simulated_rain = max(50.0, base_rain * (1.0 + rainfall_adjustment_percent / 100.0))
            future["rainfall"] = simulated_rain

        forecast = model.predict(future)
        latest = forecast.iloc[-1]

        base_yield = float(latest["yhat"])
        lower = float(latest["yhat_lower"])
        upper = float(latest["yhat_upper"])
    except NoSeasonalModelError:
        raise
    except Exception as exc:
        print(f"Failed to load seasonal forecast model ({exc}).")
        raise NoSeasonalModelError(
            f"Seasonal model for {clean_crop} in {canonical_region} "
            f"({clean_season}) could not be loaded. Retrain the seasonal models."
        ) from exc

    if is_simulated:
        mult = _compute_climate_multiplier(
            clean_crop,
            rainfall_adjustment_percent,
            temperature_adjustment_percent,
            prophet_has_rainfall_regressor=has_rainfall_reg,
        )
        base_yield *= mult
        lower *= mult
        upper *= mult

    adjusted_yield = apply_adjustments(base_yield, clean_variety, clean_cropping)
    adjusted_lower = apply_adjustments(lower, clean_variety, clean_cropping)
    adjusted_upper = apply_adjustments(upper, clean_variety, clean_cropping)

    if not is_simulated:
        cache_entry = ForecastCache(
            crop=clean_crop,
            region=canonical_region,
            variety=clean_variety,
            cropping_type=clean_cropping,
            model_version=active_model_version,
            predicted_yield=adjusted_yield,
            lower_bound=adjusted_lower,
            upper_bound=adjusted_upper,
        )
        db.add(cache_entry)
        db.commit()

    return {
        "predicted_yield": adjusted_yield,
        "lower_bound": adjusted_lower,
        "upper_bound": adjusted_upper,
        "message": (
            f"Seasonal yield prediction generated for {clean_crop} in "
            f"{canonical_region} during {clean_season} using {clean_variety} "
            f"variety and {clean_cropping} cropping."
        ),
        "season": clean_season,
        "model_version": active_model_version,
        "dataset_version": DATASET_VERSION,
        "training_records": metadata.training_records,
        "cache_hit": False,
    }
