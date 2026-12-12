"""Seasonal yield model tests.

Covers the v2 seasonal dataset rules and the absence of any annual model
or annual model_metadata fallback path.
"""

import inspect
from pathlib import Path

import pandas as pd
import pytest

from app.models.schemas import PredictionRequest
from app.services import prediction_service
from app.services.feature_engineering import prepare_yield_features
from app.services.model_evaluation import evaluate_time_holdout
from app.services.prediction_service import NoSeasonalModelError, get_prediction
from app.services.seasonal_dataset import (
    load_seasonal_dataset,
    validate_crop_season,
)
import train_model

CSV_COLUMNS = [
    "district",
    "crop",
    "season",
    "year",
    "yield_t_ha",
    "total_rainfall_mm",
    "qa_flag",
    "source_name",
    "source_url_or_file",
]


def _write_csv(tmp_path: Path, rows: list) -> Path:
    path = tmp_path / "yield_weather_ndvi_v2_corrected.csv"
    pd.DataFrame(rows, columns=CSV_COLUMNS).to_csv(path, index=False)
    return path


def _row(district, crop, season, year, yield_t_ha, qa_flag=""):
    return [
        district,
        crop,
        season,
        year,
        yield_t_ha,
        1500.0,
        qa_flag,
        "BBS Yearbook of Agricultural Statistics",
        "https://example.test/bbs.pdf",
    ]


def test_aus_aman_boro_same_district_year_survive_loading(tmp_path):
    path = _write_csv(
        tmp_path,
        [
            _row("Dhaka", "rice", "Aus", 2020, 3.0),
            _row("Dhaka", "rice", "Aman", 2020, 4.0),
            _row("Dhaka", "rice", "Boro", 2020, 5.0),
            _row("Dhaka", "rice", "Aus", 2021, 3.1),
            _row("Dhaka", "rice", "Aman", 2021, 4.1),
            _row("Dhaka", "rice", "Boro", 2021, 5.1),
        ],
    )

    data, report = load_seasonal_dataset(path)

    assert report["removed_invalid_crop_season"] == 0
    assert len(data) == 6
    same_year = data[data["year"] == 2020]
    assert set(same_year["season"]) == {"Aus", "Aman", "Boro"}
    assert same_year["region"].eq("Dhaka").all()


def test_qa_flag_and_blank_yield_are_excluded_from_training(tmp_path):
    path = _write_csv(
        tmp_path,
        [
            _row("Dhaka", "wheat", "Rabi", 2020, 3.2, qa_flag="SUSPECT_YIELD_verify_before_use"),
            _row("Dhaka", "wheat", "Rabi", 2021, ""),
            _row("Dhaka", "wheat", "Rabi", 2022, 3.4),
        ],
    )

    data, report = load_seasonal_dataset(path)

    assert report["removed_qa_flagged"] == 1
    assert report["removed_blank_yield"] == 1
    assert list(data["year"]) == [2022]
    assert data["yield"].notna().all()


def test_jute_never_enters_tha_model(tmp_path):
    path = _write_csv(
        tmp_path,
        [
            # Jute is a valid crop/season pair, but has no t/ha target in
            # the source (production is in bales). Even a populated value
            # must not enter the t/ha model.
            _row("Dhaka", "jute", "Kharif", 2020, 2.0),
            _row("Dhaka", "rice", "Aus", 2020, 3.0),
        ],
    )

    data, report = load_seasonal_dataset(path)

    assert report["removed_jute_t_ha"] == 1
    assert "Jute" not in set(data["crop"])
    assert set(data["crop"]) == {"Rice"}


def test_prediction_without_season_is_rejected():
    with pytest.raises(Exception):
        PredictionRequest(crop="Rice", region="Dhaka")


def test_unknown_or_invalid_crop_season_is_rejected_before_lookup():
    with pytest.raises(ValueError):
        validate_crop_season("Barley", "Rabi")
    with pytest.raises(ValueError):
        validate_crop_season("Rice", "Rabi")
    with pytest.raises(ValueError):
        validate_crop_season("Jute", "Rabi")


def test_valid_pair_without_trained_model_returns_no_model(monkeypatch):
    monkeypatch.setattr(
        prediction_service, "get_latest_model_metadata", lambda *a, **k: None
    )
    with pytest.raises(NoSeasonalModelError):
        get_prediction(
            crop="Wheat",
            region="Dhaka",
            season="Rabi",
            db=object(),
        )


def test_jute_valid_pair_has_no_tha_model(monkeypatch):
    # Jute is a valid Kharif pair but is excluded from t/ha training, so a
    # prediction must be a clear no-model result, not an annual fallback.
    monkeypatch.setattr(
        prediction_service, "get_latest_model_metadata", lambda *a, **k: None
    )
    with pytest.raises(NoSeasonalModelError):
        get_prediction(crop="Jute", region="Dhaka", season="Kharif", db=object())


def test_no_annual_model_or_metadata_path_is_referenced():
    source = inspect.getsource(prediction_service)
    for forbidden in (
        "get_fallback_prediction",
        "FALLBACK_MODEL_VERSION",
        "default_disk_path",
        "regional_fallback",
        "prophet-disk-v1",
    ):
        assert forbidden not in source
    assert "ModelMetadata.dataset_version == DATASET_VERSION" in source
    assert "ModelMetadata.season.ilike(clean_season)" in source


def test_trainer_is_keyed_by_season_and_labels_scope():
    source = inspect.getsource(train_model)
    assert 'groupby(["crop", "region", "season"]' in source
    assert "dataset_version=DATASET_VERSION" in source
    assert "is_pooled=False" in source
    assert "pooled_models_created" in source


def test_time_holdout_uses_latest_years_not_random_split():
    rows = []
    for year in range(2019, 2025):
        rows.append(
            {
                "crop": "Wheat",
                "region": "Dhaka",
                "season": "Rabi",
                "year": year,
                "rainfall": 1000.0 + year,
                "yield": 3.0 + (year - 2019) * 0.05,
            }
        )
    features = prepare_yield_features(pd.DataFrame(rows))

    evaluation = evaluate_time_holdout(
        features, train_model.apply_recent_anomaly_weighting, use_prophet=False
    )

    assert evaluation is not None
    assert evaluation["test_years"] == [2023, 2024]
    assert evaluation["train_years"] == [2019, 2020, 2021, 2022]


def test_dedupe_keeps_distinct_seasons_in_same_year():
    rows = []
    for season in ("Aus", "Aman", "Boro"):
        for year in (2020, 2021):
            rows.append(
                {
                    "crop": "Rice",
                    "region": "Dhaka",
                    "season": season,
                    "year": year,
                    "rainfall": 1500.0,
                    "yield": 3.0 + (year - 2020) * 0.1,
                }
            )
    features = prepare_yield_features(pd.DataFrame(rows))

    # Three seasons x two years, no cross-season year dedupe.
    assert len(features) == 6
    assert features["year"].nunique() == 2


def test_purge_removes_only_annual_artefacts(tmp_path, monkeypatch):
    monkeypatch.setattr(train_model, "MODEL_DIR", str(tmp_path))
    annual = tmp_path / "rice__dhaka.pkl"
    seasonal = tmp_path / "rice__dhaka__boro__prophet-v2-run.pkl"
    annual.write_bytes(b"old")
    seasonal.write_bytes(b"new")

    removed = train_model.purge_annual_models()

    assert removed == 1
    assert not annual.exists()
    assert seasonal.exists()
