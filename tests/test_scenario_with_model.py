"""Local regression model fixture: checks real scenario math without production data."""
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import pandas as pd
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import models  # noqa: F401
from app.database import Base
from app.models.model_metadata import ModelMetadata
from app.services.model_evaluation import RegressionForecast
from app.services.prediction_service import NoSeasonalModelError
from app.services.scenario_service import compute
from app.services.seasonal_dataset import DATASET_VERSION


def test_simulation_changes_with_rain_and_temperature(monkeypatch):
    monkeypatch.delenv("FIELD_FORECAST_CATALOG", raising=False)
    root = Path(__file__).resolve().parents[1]
    models_root = root / "app" / "data" / "models"
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    try:
        with TemporaryDirectory(prefix="qa-scenario-", dir=models_root) as folder, Session(engine) as db:
            path = Path(folder) / "model.pkl"
            frame = pd.DataFrame({
                "ds": pd.date_range("2015-01-01", periods=9, freq="YS"),
                "y": [4.1, 4.3, 4.2, 4.4, 4.5, 4.6, 4.5, 4.7, 4.8],
            })
            joblib.dump(RegressionForecast().fit(frame), path)
            db.add(ModelMetadata(
                model_name="QA regression", model_version="qa-regression",
                crop="Rice", region="Rangpur", season="Boro",
                dataset_version=DATASET_VERSION, model_path=str(path.relative_to(root)),
                training_records=len(frame),
            ))
            db.commit()

            controls = dict(crop="Rice", region="Rangpur", season="Boro", db=db)
            baseline = compute(**controls)
            dry = compute(**controls, rainfall_pct=-35)
            hot = compute(**controls, temperature_pct=20)
            assert baseline.adjusted_yield == baseline.original_yield
            for result in [dry, hot]:
                assert result.original_yield == baseline.original_yield
                assert result.adjusted_yield < baseline.original_yield
                assert result.lower_bound <= result.adjusted_yield <= result.upper_bound
            with pytest.raises(NoSeasonalModelError):
                compute(crop="Rice", region="Dhaka", season="Boro", db=db, rainfall_pct=-35)
    finally:
        engine.dispose()
