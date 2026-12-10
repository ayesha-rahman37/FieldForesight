"""Train and evaluate yield models by crop + region + season.

The annual model is replaced. Every model is keyed by
``(crop, region, season)`` and the seasonal training dataset, evaluated on
a time-based holdout of the latest years (never a random split). Groups
with too few observations are skipped and reported; no pooled or annual
fallback model is silently created.
"""

import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import joblib
import pandas as pd

from app.database import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.models.crop import Crop
from app.models.historical_yield import HistoricalYield
from app.models.model_metadata import ModelMetadata
from app.models.processed_dataset import ProcessedDataset
from app.models.region import Region
from app.services.feature_engineering import prepare_yield_features
from app.services.model_evaluation import evaluate_time_holdout, fit_forecast
from app.services.seasonal_dataset import DATASET_VERSION

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = str(BASE_DIR / "app" / "data")
MODEL_DIR = str(BASE_DIR / "app" / "data" / "models")
REPORT_PATH = os.path.join(MODEL_DIR, "seasonal_training_report.json")

RECENT_YEARS_COUNT = 3
RECENT_YEAR_WEIGHT_MULTIPLIER = 3
MIN_OBSERVATIONS = 4


def apply_recent_anomaly_weighting(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df.copy()

    max_year = int(df["year"].max())
    cutoff_year = max_year - RECENT_YEARS_COUNT + 1

    recent_rows = df[df["year"] >= cutoff_year]
    older_rows = df[df["year"] < cutoff_year]

    if recent_rows.empty:
        return df.sort_values("ds").reset_index(drop=True)

    duplicated_recent = pd.concat(
        [recent_rows] * RECENT_YEAR_WEIGHT_MULTIPLIER,
        ignore_index=True,
    )

    weighted_df = pd.concat([older_rows, duplicated_recent], ignore_index=True)
    return weighted_df.sort_values("ds").reset_index(drop=True)


def make_model_filename(crop: str, region: str, season: str) -> str:
    crop_part = crop.strip().lower().replace(" ", "_")
    region_part = region.strip().lower().replace(" ", "_")
    season_part = season.strip().lower().replace(" ", "_")
    return f"{crop_part}__{region_part}__{season_part}.pkl"


def purge_annual_models() -> int:
    """Remove old annual ``crop__region.pkl`` artefacts from disk.

    A seasonal artefact has four ``__``-separated parts:
    ``crop__region__season__version.pkl``. Anything shorter is the old
    annual model and must not remain loadable. ``*.pkl`` is gitignored,
    so this must run on every machine that holds model artefacts.
    """
    removed = 0
    models_dir = Path(MODEL_DIR)
    if not models_dir.exists():
        return removed
    for path in models_dir.glob("*.pkl"):
        if len(path.stem.split("__")) < 4:
            path.unlink()
            removed += 1
    return removed


def load_database_data(db) -> pd.DataFrame:
    records = (
        db.query(HistoricalYield, Crop.name, Region.name)
        .join(Crop, HistoricalYield.crop_id == Crop.id)
        .join(Region, HistoricalYield.region_id == Region.id)
        .all()
    )

    rows = []
    for record, crop_name, region_name in records:
        rows.append(
            {
                "crop": crop_name,
                "region": region_name,
                "season": record.season,
                "year": record.year,
                "rainfall": record.rainfall,
                "yield": record.yield_value,
            }
        )

    return pd.DataFrame(rows)


def save_processed_dataset(
    db, crop: str, region: str, season: str, data: pd.DataFrame
) -> None:
    (
        db.query(ProcessedDataset)
        .filter(
            ProcessedDataset.crop == crop,
            ProcessedDataset.region == region,
            ProcessedDataset.season == season,
        )
        .delete(synchronize_session=False)
    )

    for _, row in data.iterrows():
        record = ProcessedDataset(
            crop=crop,
            region=region,
            season=season,
            year=int(row["year"]),
            rainfall=float(row["rainfall"]),
            yield_value=float(row["y"]),
            year_index=float(row["year_index"]),
            lag_yield=float(row["lag_yield"]),
            yield_change=float(row["yield_change"]),
            rolling_yield_mean=float(row["rolling_yield_mean"]),
            yield_anomaly=float(row["yield_anomaly"]),
            anomaly_score=float(row["anomaly_score"]),
            is_recent=int(row["is_recent"]),
        )
        db.add(record)


def _aggregate_metrics(trained: list) -> dict:
    """Group-weighted holdout metrics per crop + season."""
    buckets = defaultdict(list)
    for item in trained:
        key = f"{item['crop']}::{item['season']}"
        buckets[key].append(item)

    summary = {}
    for key, items in sorted(buckets.items()):
        weights = [max(1, item["evaluation_records"]) for item in items]
        total_weight = sum(weights)
        summary[key] = {
            "groups": len(items),
            "observations": sum(item["training_records"] for item in items),
            "holdout_records": sum(item["evaluation_records"] for item in items),
            "mae": round(
                sum(item["mae"] * w for item, w in zip(items, weights))
                / total_weight,
                4,
            ),
            "rmse": round(
                sum(item["rmse"] * w for item, w in zip(items, weights))
                / total_weight,
                4,
            ),
            "mape": round(
                sum(item["mape"] * w for item, w in zip(items, weights))
                / total_weight,
                4,
            ),
        }
    return summary


def train_models() -> dict:
    Base.metadata.create_all(bind=engine)
    os.makedirs(MODEL_DIR, exist_ok=True)

    db = SessionLocal()
    try:
        removed_artefacts = purge_annual_models()

        # Requirement: remove old (annual) metadata before retraining.
        deleted_metadata = db.query(ModelMetadata).delete(synchronize_session=False)
        db.commit()

        raw_data = load_database_data(db)
        if raw_data.empty:
            raise ValueError(
                "No seasonal historical yield data found in the database. "
                "Run app/scripts/load_data.py first."
            )
        if raw_data["season"].isna().any():
            raise ValueError(
                "Historical rows without a season cannot be trained. Reload the training dataset."
            )

        run_id = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        use_prophet = os.environ.get("FIELD_MODEL", "auto").lower() != "regression"
        grouped = raw_data.groupby(["crop", "region", "season"], sort=True)

        trained = []
        skipped = []
        total_groups = int(grouped.ngroups)

        for (crop, region, season), group in grouped:
            features = prepare_yield_features(
                group[["crop", "region", "season", "year", "rainfall", "yield"]]
            )
            if len(features) < MIN_OBSERVATIONS:
                skipped.append(
                    {
                        "crop": crop,
                        "region": region,
                        "season": season,
                        "observations": len(features),
                        "reason": f"insufficient_observations (<{MIN_OBSERVATIONS})",
                    }
                )
                continue

            evaluation = evaluate_time_holdout(
                features, apply_recent_anomaly_weighting, use_prophet
            )
            if evaluation is None:
                skipped.append(
                    {
                        "crop": crop,
                        "region": region,
                        "season": season,
                        "observations": len(features),
                        "reason": "no time-based holdout (needs at least 3 distinct years)",
                    }
                )
                continue

            weighted_data = apply_recent_anomaly_weighting(features)
            try:
                model = fit_forecast(weighted_data, use_prophet)
            except Exception as exc:
                if not use_prophet or not any(
                    token in str(exc).lower()
                    for token in ("4551", "application control policy")
                ):
                    skipped.append(
                        {
                            "crop": crop,
                            "region": region,
                            "season": season,
                            "observations": len(features),
                            "reason": f"model_fit_error ({type(exc).__name__})",
                        }
                    )
                    continue
                print("Prophet blocked by Windows; using regression for remaining models.")
                use_prophet = False
                evaluation = evaluate_time_holdout(
                    features, apply_recent_anomaly_weighting, False
                )
                model = fit_forecast(weighted_data, False)

            model_version = (
                ("prophet-" if use_prophet else "regression-")
                + f"{DATASET_VERSION}-{run_id}-{season.lower()}"
            )

            filename = make_model_filename(crop, region, season)
            filename = filename[:-4] + "__" + model_version + ".pkl"
            model_path = os.path.join(MODEL_DIR, filename)
            joblib.dump(model, model_path)

            save_processed_dataset(db, crop, region, season, features)

            relative_model_path = os.path.relpath(model_path, BASE_DIR)

            metadata = ModelMetadata(
                model_name=(
                    "Seasonal Prophet Yield Forecast"
                    if use_prophet
                    else "Seasonal Regression Yield Forecast"
                ),
                model_version=model_version,
                crop=crop,
                region=region,
                season=season,
                dataset_version=DATASET_VERSION,
                is_pooled=False,
                model_path=relative_model_path,
                training_records=len(features),
                mae=evaluation["mae"],
                rmse=evaluation["rmse"],
                mape=evaluation["mape"],
                recent_weighting_enabled=True,
            )
            db.add(metadata)
            trained.append(
                {
                    "crop": crop,
                    "region": region,
                    "season": season,
                    "model_version": model_version,
                    "training_records": len(features),
                    "evaluation_records": evaluation["evaluation_records"],
                    "train_years": evaluation["train_years"],
                    "test_years": evaluation["test_years"],
                    "mae": evaluation["mae"],
                    "rmse": evaluation["rmse"],
                    "mape": evaluation["mape"],
                }
            )
            print(
                f"Trained {model_version} for {crop} / {region} / {season} "
                f"(train={len(features)}, holdout={evaluation['test_years']}, "
                f"MAE={evaluation['mae']}, RMSE={evaluation['rmse']}, "
                f"MAPE={evaluation['mape']})"
            )

        db.commit()
        report = {
            "dataset_version": DATASET_VERSION,
            "run_id": run_id,
            "trained_groups": len(trained),
            "skipped_groups": len(skipped),
            "total_groups": total_groups,
            "pooled_models_created": 0,
            "annual_artefacts_removed": removed_artefacts,
            "old_metadata_rows_deleted": int(deleted_metadata),
            "trained": trained,
            "skipped": skipped,
            "metrics_by_crop_season": _aggregate_metrics(trained),
        }
        with open(REPORT_PATH, "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)

        print(
            f"Training completed: {len(trained)} seasonal models trained, "
            f"{len(skipped)} groups skipped, {removed_artefacts} annual "
            f"artefacts removed, {deleted_metadata} old metadata rows deleted."
        )
        print(json.dumps(report["metrics_by_crop_season"], indent=2))
        return report
    finally:
        db.close()


if __name__ == "__main__":
    train_models()
