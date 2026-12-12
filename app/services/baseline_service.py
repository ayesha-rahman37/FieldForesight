"""BBS district-season yield baseline lookup (rulebook K-B1..K-B5, H-R1).

Data: app/data/bbs_district_season_yield_baseline.csv
(BBS Yearbook of Agricultural Statistics via yield_v2_corrected.csv;
qa_flag rows were already excluded when the file was computed — K-B3.)

Semantics (PDF section K):
- Exact district + crop + season match only. Missing = None; neighbours
  or other seasons are NEVER borrowed (K-B2).
- The median is the baseline; mean/latest are context only (K-B1).
- n_years == 1 rows are flagged low-confidence (K-B5).
- Median == 0: no deficit % is computed (no division by zero, K-B5).
- Jute has no baseline (yields blank, production in bales — K-B4), no
  bale-to-tonne conversion is attempted.

The deficit-% alert thresholds themselves stay null/team-provisional
(G-Y1a/G-Y1b, H-R2): this service only supplies the sourced baseline.
"""

from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path
from typing import Dict, Optional

from app.data.district_coordinates import normalize_region_name

_CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "bbs_district_season_yield_baseline.csv"

def _f(value: str) -> Optional[float]:
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


@lru_cache(maxsize=1)
def _load() -> Dict[tuple, Dict]:
    index: Dict[tuple, Dict] = {}
    with _CSV_PATH.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            key = (
                row["district"].strip().lower(),
                row["crop"].strip().lower(),
                row["season"].strip().lower(),
            )
            n_years = int(row["n_years"]) if (row.get("n_years") or "").isdigit() else None
            index[key] = {
                "district": row["district"].strip(),
                "crop": row["crop"].strip(),
                "season": row["season"].strip(),
                "n_years": n_years,
                "years": (row.get("years") or "").strip(),
                "median_t_ha": _f(row.get("baseline_median_t_ha", "")),
                "mean_t_ha": _f(row.get("baseline_mean_t_ha", "")),
                "latest_t_ha": _f(row.get("latest_yield_t_ha", "")),
                "latest_year": (row.get("latest_year") or "").strip(),
                "source": (row.get("source") or "").strip(),
                "low_confidence": n_years == 1,
            }
    return index


def get_baseline(
    district: Optional[str],
    crop: Optional[str],
    season: Optional[str],
) -> Optional[Dict]:
    """Exact-match BBS baseline, or None (never borrows neighbours/seasons).

    Returns the row dict plus:
    - ``usable_for_deficit_pct``: median is present and > 0 (K-B5)
    - ``rule_ids``: ["K-B1", ...] provenance for honesty-gate source_doc
    """
    if not district or not crop or not season:
        return None
    canonical = normalize_region_name(district)
    key = (canonical.strip().lower(), crop.strip().lower(), season.strip().lower())
    row = _load().get(key)
    if row is None:
        return None
    out = dict(row)
    median = out.get("median_t_ha")
    out["usable_for_deficit_pct"] = median is not None and median > 0
    out["rule_ids"] = ["K-B1", "K-B2"] + (["K-B5"] if out["low_confidence"] or median == 0 else [])
    return out


def deficit_pct(predicted_yield: float, baseline: Optional[Dict]) -> Optional[float]:
    """(baseline - predicted) / baseline * 100, or None when not computable.

    None when baseline is missing, median is 0/missing (K-B5), or the
    predicted yield is not positive. Informational only — the alert
    thresholds for deficit % remain null/team-provisional (G-Y1a/b).
    """
    if not baseline or not baseline.get("usable_for_deficit_pct"):
        return None
    median = baseline["median_t_ha"]
    if predicted_yield is None or predicted_yield <= 0 or not median:
        return None
    return round((median - predicted_yield) / median * 100.0, 2)
