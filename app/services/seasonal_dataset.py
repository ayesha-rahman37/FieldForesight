"""Seasonal yield dataset scope and loading rules.

The annual yield model is replaced by a per-(crop, region, season) model.
This module is the single place that defines:

* the only valid crop/season pairs (from the seasonal dataset spec),
* the dataset version (``v3``),
* how the current CSV is filtered before anything reaches the database or
  the trainer.

The current source is the real filtered training export
(``training_data_filtered.csv``) supplied for the model. It has no QA flag
column, so no rows are excluded on QA grounds.

Rules, applied in order and never imputed:

1. only valid crop/season pairs are accepted;
2. rows with a non-empty ``qa_flag`` are excluded until verified;
3. jute is excluded from the t/ha target (production is in bales and
   there is no sourced bale -> tonne conversion);
4. rows with a blank ``yield_t_ha`` are dropped;
5. duplicate crop + region + season + year keys are dropped.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Tuple

import pandas as pd

from app.data.district_coordinates import normalize_region_name

DATASET_VERSION = "v3"
DATASET_FILENAME = "training_data_filtered.csv"
TARGET_COLUMN = "yield_t_ha"

# Authoritative crop/season pairs for the seasonal model.
CROP_SEASON_PAIRS: Dict[str, Tuple[str, ...]] = {
    "Rice": ("Aus", "Aman", "Boro"),
    "Maize": ("Rabi", "Kharif"),
    "Wheat": ("Rabi",),
    "Potato": ("Rabi",),
    "Mustard": ("Rabi",),
    "Lentil": ("Rabi",),
    "Jute": ("Kharif",),
}

ALL_SEASONS = ("Aus", "Aman", "Boro", "Rabi", "Kharif")

# Jute is a valid crop/season pair but its published target is bale/ha.
# It must never enter the t/ha model.
T_HA_EXCLUDED_CROPS = frozenset({"Jute"})

REQUIRED_COLUMNS = {"district", "crop", "season", "year", TARGET_COLUMN}


def normalize_crop(value: Any) -> str:
    return str(value).strip().title()


def normalize_season(value: Any) -> str:
    return str(value).strip().title()


def valid_seasons_for_crop(crop: str) -> Tuple[str, ...]:
    return CROP_SEASON_PAIRS.get(normalize_crop(crop), ())


def is_valid_crop_season(crop: str, season: str) -> bool:
    return normalize_season(season) in valid_seasons_for_crop(crop)


def validate_crop_season(crop: str, season: str) -> Tuple[str, str]:
    """Return canonical (crop, season) or raise a clear ``ValueError``."""
    clean_crop = normalize_crop(crop)
    clean_season = normalize_season(season)
    if clean_crop not in CROP_SEASON_PAIRS:
        raise ValueError(
            f"Unsupported crop '{crop}'. Seasonal models exist only for: "
            + ", ".join(sorted(CROP_SEASON_PAIRS))
        )
    if clean_season not in CROP_SEASON_PAIRS[clean_crop]:
        raise ValueError(
            f"Invalid season '{season}' for {clean_crop}. Valid season(s): "
            + ", ".join(CROP_SEASON_PAIRS[clean_crop])
        )
    return clean_crop, clean_season


def _is_blank(series: pd.Series) -> pd.Series:
    return series.isna() | (series.astype("string").str.strip().fillna("") == "")


def load_seasonal_dataset(csv_path: Path | str) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Load and filter the seasonal training CSV.

    Returns ``(dataframe, report)`` where the dataframe has columns
    ``crop, region, season, year, rainfall, yield, source_name, source_url,
    qa_flag``. Nothing is imputed and no yield is fabricated.
    """
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"Seasonal dataset not found: {path}")

    raw = pd.read_csv(path)
    missing = REQUIRED_COLUMNS - set(raw.columns)
    if missing:
        raise ValueError(
            "Seasonal dataset is missing required columns: "
            + ", ".join(sorted(missing))
        )

    report: Dict[str, Any] = {
        "dataset": path.name,
        "dataset_version": DATASET_VERSION,
        "total_rows": int(len(raw)),
        "removed_invalid_crop_season": 0,
        "removed_qa_flagged": 0,
        "removed_jute_t_ha": 0,
        "removed_blank_yield": 0,
        "removed_duplicate_keys": 0,
        "loaded_rows": 0,
        "by_crop_season": {},
    }

    df = raw.copy()
    df["crop"] = df["crop"].map(normalize_crop)
    df["season"] = df["season"].map(normalize_season)
    df["region"] = df["district"].map(normalize_region_name)
    df["rainfall"] = pd.to_numeric(df.get("total_rainfall_mm"), errors="coerce")
    df["yield"] = pd.to_numeric(df[TARGET_COLUMN], errors="coerce")
    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    df["qa_flag"] = df.get("qa_flag")
    # The real training export has no per-row source columns. Record the
    # dataset file itself so every seeded row still points at its origin.
    source_names = df.get("source_name")
    df["source_name"] = (
        source_names if source_names is not None else path.name
    )
    df["source_url"] = df.get("source_url_or_file")

    # 1. Only valid crop/season pairs enter the model.
    valid_pair = df.apply(
        lambda row: is_valid_crop_season(row["crop"], row["season"]), axis=1
    )
    report["removed_invalid_crop_season"] = int((~valid_pair).sum())
    df = df[valid_pair]

    # 2. Unverified QA-flagged rows stay out until verified.
    qa_nonempty = ~_is_blank(df["qa_flag"])
    report["removed_qa_flagged"] = int(qa_nonempty.sum())
    df = df[~qa_nonempty]

    # 3. Jute has no t/ha target in the source data.
    is_jute = df["crop"].isin(T_HA_EXCLUDED_CROPS)
    report["removed_jute_t_ha"] = int(is_jute.sum())
    df = df[~is_jute]

    # 4. Blank yield is excluded, never imputed or fabricated.
    blank_yield = df["yield"].isna()
    report["removed_blank_yield"] = int(blank_yield.sum())
    df = df[~blank_yield]

    # 5. A season is part of the training key, so the same year may appear
    #    for Aus, Aman and Boro.
    key = ["crop", "region", "season", "year"]
    duplicates = df.duplicated(subset=key, keep="last")
    report["removed_duplicate_keys"] = int(duplicates.sum())
    df = df[~duplicates]

    df = df[df["year"].notna()].copy()
    df["year"] = df["year"].astype(int)
    df["yield"] = df["yield"].astype(float)

    columns = [
        "crop",
        "region",
        "season",
        "year",
        "rainfall",
        "yield",
        "source_name",
        "source_url",
        "qa_flag",
    ]
    df = df[columns].reset_index(drop=True)

    report["loaded_rows"] = int(len(df))
    report["by_crop_season"] = {
        f"{crop}::{season}": int(count)
        for (crop, season), count in (
            df.groupby(["crop", "season"]).size().sort_index().items()
        )
    }
    return df, report
