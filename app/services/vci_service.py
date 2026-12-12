"""Vegetation Condition Index (VCI) computation — rulebook K-V1..K-V8/H-R4.

SPEC IMPLEMENTATION ONLY: app/data/vci_config.json records the pipeline
spec (MODIS MOD13Q1.061, 250 m, 16-day, scale 0.0001, QA masking,
2001-2020 same-pixel/same-composite baseline, MCD12Q1 class-12 cropland
mask). No MODIS raster pipeline has run in this app yet, so these pure
functions operate on caller-supplied NDVI observations/baseline extrema.
Until real QA-passed MODIS data is processed, NDVI stays
informational-only and no NDVI stress alert fires (K section header).

Classes (H-R4/K-V4): <10 extreme, 10-20 severe, 20-30 moderate,
30-40 mild, >40 none.
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path
from typing import Dict, Iterable, List, Optional

_CONFIG_PATH = Path(__file__).resolve().parent.parent / "data" / "vci_config.json"


def load_vci_config() -> Dict:
    return json.loads(_CONFIG_PATH.read_text(encoding="utf-8"))


def scale_ndvi(raw_value: Optional[float], qa_passed: bool) -> Optional[float]:
    """Apply the MOD13Q1 scale factor (0.0001) to QA-passed values only (K-V1)."""
    if raw_value is None or not qa_passed:
        return None
    return float(raw_value) * 0.0001


def compute_vci(
    ndvi: Optional[float],
    baseline_min: Optional[float],
    baseline_max: Optional[float],
) -> Optional[float]:
    """VCI = 100 x (NDVI - min) / (max - min) for the pixel's own history (K-V2).

    Returns None when any input is missing or max <= min (no division).
    """
    if ndvi is None or baseline_min is None or baseline_max is None:
        return None
    if baseline_max <= baseline_min:
        return None
    return 100.0 * (float(ndvi) - float(baseline_min)) / (float(baseline_max) - float(baseline_min))


def classify_vci(vci: Optional[float]) -> Optional[str]:
    """H-R4/K-V4 classes: <10 extreme, 10-20 severe, 20-30 moderate, 30-40 mild, >40 none."""
    if vci is None:
        return None
    v = float(vci)
    if v < 10:
        return "extreme"
    if v < 20:
        return "severe"
    if v < 30:
        return "moderate"
    if v < 40:
        return "mild"
    return "none"


def district_vci_summary(vci_values: Iterable[Optional[float]]) -> Dict:
    """District median VCI + per-class area shares (K-V4: show both).

    None values (masked/non-cropland/missing) are excluded from the
    median and shares; their count is reported separately.
    """
    values: List[float] = []
    missing = 0
    for v in vci_values:
        if v is None:
            missing += 1
        else:
            values.append(float(v))
    shares: Dict[str, float] = {}
    if values:
        counts: Dict[str, int] = {}
        for v in values:
            label = classify_vci(v) or "none"
            counts[label] = counts.get(label, 0) + 1
        shares = {k: round(c / len(values) * 100.0, 2) for k, c in sorted(counts.items())}
    return {
        "median_vci": round(statistics.median(values), 2) if values else None,
        "class_shares_pct": shares,
        "n_valid": len(values),
        "n_missing": missing,
        "status": "spec_only_not_run",
    }
