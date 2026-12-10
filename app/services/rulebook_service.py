"""Rulebook service — the ONLY app module that reads rulebook/rules.yaml.

Loads the rulebook once (cached), exposes get_rule / list_rules /
match_rules. Matching semantics (Phase 2 spec):

- enabled=true, crop and season match (rulebook season tokens;
  Kharif-1 does not match Kharif), stage matches or rule has no
  machine stage (stage_ids is null for every current rule),
  variety scope (when present) matches the context variety.
- numeric rules: machine condition must be evaluable (all needed
  forecast/field values present in context) and true. A missing
  value means no match, never a guess.
- qualitative rules: auto-match only with a stage match
  (effective stage ids contain context.stage_id). With no stage_id
  they are reachable only by explicit lookup (get_rule). Effective
  stage ids come from rulebook stage_ids when set, else keyword
  derivation from stage_text (see _STAGE_KEYWORDS).
- informational rules: never auto-matched.
- Region-keyed numeric rules (C-T7) use scope_regions thresholds.

No file other than this module (and rulebook/validate_rulebook.py,
outside app/) may open rules.yaml — enforced by tests (Phase 5).
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

logger = logging.getLogger(__name__)

_SERVICE_DIR = Path(__file__).resolve().parent
REPO_ROOT = _SERVICE_DIR.parent.parent


def _candidates() -> List[Path]:
    return [
        REPO_ROOT / "rulebook" / "rules.yaml",
        Path.cwd() / "rulebook" / "rules.yaml",
    ]


def rulebook_path() -> Path:
    for candidate in _candidates():
        if candidate.exists():
            return candidate
    return _candidates()[0]


_CACHE: Dict[str, Any] = {}


def _load() -> Dict[str, Any]:
    path = rulebook_path()
    key = str(path)
    if _CACHE.get("path") == key and "data" in _CACHE:
        return _CACHE["data"]
    raw = path.read_bytes()
    data = yaml.safe_load(raw.decode("utf-8")) or {}
    version_hash = hashlib.sha256(raw).hexdigest()
    _CACHE["path"] = key
    _CACHE["data"] = data
    _CACHE["hash"] = version_hash
    return data


def reload_rulebook() -> None:
    _CACHE.clear()


def rulebook_version() -> str:
    _load()
    return _CACHE.get("hash", "")


def _all_rules() -> List[Dict[str, Any]]:
    return list(_load().get("rules") or [])


def list_decisions() -> List[Dict[str, Any]]:
    return list(_load().get("decisions") or [])


def get_rule(rule_id: str) -> Optional[Dict[str, Any]]:
    for rule in _all_rules():
        if rule.get("id") == rule_id:
            return dict(rule)
    return None


def list_rules(
    *,
    crop: Optional[str] = None,
    season: Optional[str] = None,
    section: Optional[str] = None,
    enabled: Optional[bool] = None,
    trigger_type: Optional[str] = None,
    hazard: Optional[str] = None,
) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for rule in _all_rules():
        if crop and not _crop_matches(rule, crop):
            continue
        if season and not _season_matches(rule, season):
            continue
        if section and rule.get("section") != section:
            continue
        if enabled is not None and bool(rule.get("enabled")) != enabled:
            continue
        if trigger_type and rule.get("trigger_type") != trigger_type:
            continue
        if hazard and rule.get("hazard") != hazard:
            continue
        out.append(dict(rule))
    return out




# ---------------------------------------------------------------------------
# Canonical stages (rulebook/stages.yaml, from D-C rules)
# ---------------------------------------------------------------------------
_STAGE_KEYWORDS = [
    ("germination", "germination"),
    ("seedling", "seedling"),
    ("transplant", "seedling"),
    ("vegetative", "vegetative"),
    ("tillering", "tillering"),
    ("crown-root", "crown_root"),
    ("crown root", "crown_root"),
    ("stolon", "stolon"),
    ("earthing", "earthing_up"),
    ("panicle initiation", "pi"),
    ("heading", "heading"),
    ("flowering", "flowering"),
    ("tuber formation", "tuber_formation"),
    ("tuber bulking", "tuber_bulking"),
    ("siliqua", "siliqua"),
    ("seed stage", "seed_stage"),
    ("grain formation", "grain_filling"),
    ("grain filling", "grain_filling"),
    ("maturity", "maturity"),
]


def load_stages() -> Dict[str, Any]:
    """Canonical stage list + per-crop DAS windows from rulebook/stages.yaml."""
    if "stages" in _CACHE:
        return _CACHE["stages"]
    path = rulebook_path().parent / "stages.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {} if path.exists() else {}
    _CACHE["stages"] = data
    return data


def canonical_stage_ids() -> List[str]:
    return [s["id"] for s in load_stages().get("stages", [])]


def effective_stage_ids(rule: Dict[str, Any]) -> List[str]:
    """Explicit stage_ids if set, else keyword-derived from stage_text."""
    if rule.get("stage_ids"):
        return list(rule["stage_ids"])
    text = str(rule.get("stage_text") or "").lower()
    if text.strip() == "pi":
        return ["pi"]
    out: List[str] = []
    for phrase, stage_id in _STAGE_KEYWORDS:
        if phrase in text and stage_id not in out:
            out.append(stage_id)
    if " pi" in f" {text} " or text.startswith("pi "):
        if "pi" not in out:
            out.append("pi")
    return out


def stage_at(crop: Optional[str], season: Optional[str], days_since_sowing: Optional[int]) -> Optional[str]:
    """Canonical stage id from DAS windows (rulebook/stages.yaml), or None.

    Only DAS windows are evaluable from days_since_sowing; rice seedling
    ages are nursery ages (pre-transplant) and rice/lentil/maize/jute
    stage splits are null in the D-C rules, so those return None.
    """
    if days_since_sowing is None or not crop:
        return None
    windows = (load_stages().get("windows") or {}).get(crop.strip().lower()) or {}
    # Season key may be absent for single-season crops in the file layout.
    season_windows = windows.get(season) if season else None
    if season_windows is None:
        # Fall back to the only season defined for this crop, if any.
        season_windows = next(iter(windows.values()), {}) if len(windows) == 1 else {}
    for stage_id, window in (season_windows or {}).items():
        if window.get("unit") != "das":
            continue
        lo = window.get("min")
        hi = window.get("max")
        if lo is not None and days_since_sowing < lo:
            continue
        if hi is not None and days_since_sowing > hi:
            continue
        return stage_id
    return None


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------
_SEASON_TOKENS = ("Kharif-1", "Kharif", "Boro", "Aman", "Aus", "Rabi")


def anchor_at(
    crop: Optional[str],
    days: Optional[float],
    *,
    unit: str = "das",
    season: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Section-K stage anchors matching an explicit day count (K-S1..K-S11).

    Anchors are labelled reference points, NOT generic windows: this
    helper never feeds stage_at()/auto-matching. ``unit`` must match the
    anchor's own unit (DAS anchors are never converted to DAT, K-S4);
    callers pass DAT days explicitly for DAT anchors. ``season`` selects
    the season bucket when given; all-seasons/transplanted buckets are
    always considered.
    """
    if days is None or not crop:
        return []
    crop_anchors = (load_stages().get("anchors") or {}).get(crop.strip().lower()) or {}
    buckets = ["all_seasons", "transplanted"]
    if season:
        buckets.append(season)
    # Season-less crops (lentil/jute) key anchors by their single season.
    if not season and len(crop_anchors) == 1:
        buckets.append(next(iter(crop_anchors)))
    out: List[Dict[str, Any]] = []
    for bucket in buckets:
        for entry in crop_anchors.get(bucket) or []:
            if entry.get("unit") != unit:
                continue
            lo, hi = entry.get("min"), entry.get("max")
            if lo is not None and days < lo:
                continue
            if hi is not None and days > hi:
                continue
            out.append({**entry, "kind": "anchor", "season_bucket": bucket, "crop": crop})
    return out


def _crop_matches(rule: Dict[str, Any], crop: Optional[str]) -> bool:
    rule_crop = str(rule.get("crop") or "").strip().lower()
    if not crop:
        return False
    wanted = crop.strip().lower()
    if rule_crop in ("all crops", "all"):
        return True
    parts = [p.strip().lower() for p in rule_crop.split(",")]
    if wanted in parts:
        return True
    # Subtype crops such as "rice grain" / "rice seed" / "wheat seed".
    return any(part.startswith(wanted + " ") for part in parts)


def _season_matches(rule: Dict[str, Any], season: Optional[str]) -> bool:
    rule_season = str(rule.get("season") or "").strip()
    if not rule_season or rule_season.lower() == "all":
        return True
    if not season:
        return False
    wanted = season.strip()
    if wanted not in _SEASON_TOKENS:
        return False
    # Token-boundary match: "Kharif" must not match "Kharif-1".
    import re

    tokens = re.findall(r"Kharif-1|Kharif|Boro|Aman|Aus|Rabi", rule_season)
    return wanted in tokens


_FORECAST_ALIASES = {
    "temperature_max": "tmax_c",
    "temperature_min": "tmin_c",
    "temperature_mean": "tmean_c",
    "precipitation_mm": "rain_mm",
    "precipitation_probability": "rain_probability_pct",
    "humidity_mean": "rh_pct",
    "wind_speed_max": "wind_kmh",
}


def _normalize_values(values: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, value in (values or {}).items():
        out[_FORECAST_ALIASES.get(key, key)] = value
    return out


def _compare(actual: float, op: str, threshold: float) -> bool:
    if op == ">":
        return actual > threshold
    if op == ">=":
        return actual >= threshold
    if op == "<":
        return actual < threshold
    if op == "<=":
        return actual <= threshold
    if op == "==":
        return actual == threshold
    return False


def _eval_condition(rule: Dict[str, Any], values: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Return matched condition details, or None (unevaluable/false)."""
    cond = rule.get("condition")
    if not cond:
        return None
    matched: List[Dict[str, Any]] = []
    for logic, entries in cond.items():
        entry_results: List[Optional[bool]] = []
        for entry in entries or []:
            variable = entry.get("variable")
            if variable not in values or values.get(variable) is None:
                entry_results.append(None)  # missing -> unevaluable entry
                continue
            try:
                actual = float(values[variable])
                threshold = float(entry.get("value"))
            except (TypeError, ValueError):
                entry_results.append(None)
                continue
            ok = _compare(actual, entry.get("op", "=="), threshold)
            entry_results.append(ok)
            if ok:
                matched.append({
                    "variable": variable,
                    "op": entry.get("op"),
                    "threshold": entry.get("value"),
                    "unit": entry.get("unit"),
                    "actual": actual,
                })
        if logic == "all":
            # Any missing/false entry means the condition cannot be proven true.
            if any(r is not True for r in entry_results):
                return None
        else:  # any
            # One true entry decides it; missing entries only block when
            # no entry is true (outcome undecided -> no match, never guess).
            if not any(r is True for r in entry_results):
                return None
    return {"values": matched}


def _variety_matches(rule: Dict[str, Any], variety: Optional[str]) -> bool:
    scope = rule.get("scope_variety")
    if not scope:
        return True
    if not variety:
        return False
    def norm(text: str) -> str:
        return text.lower().replace("_", "").replace(" ", "").replace("-", "")
    return norm(scope) in norm(variety) or norm(variety) in norm(scope)


def match_rules(
    *,
    crop: Optional[str] = None,
    season: Optional[str] = None,
    region: Optional[str] = None,
    stage_id: Optional[str] = None,
    days_since_sowing: Optional[int] = None,
    forecast: Optional[Dict[str, Any]] = None,
    variety: Optional[str] = None,
    rules: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Return auto-matched enabled rules for a context (see module docstring)."""
    values = _normalize_values(forecast or {})
    if stage_id is None and days_since_sowing is not None:
        stage_id = stage_at(crop, season, days_since_sowing)
    # Field/plan values may also be supplied through the forecast dict.
    pool = rules if rules is not None else _all_rules()
    version = rulebook_version() if rules is None else "test"
    matches: List[Dict[str, Any]] = []
    for rule in pool:
        if not rule.get("enabled"):
            continue
        if not _crop_matches(rule, crop) or not _season_matches(rule, season):
            continue
        if not _variety_matches(rule, variety):
            continue
        eff_stages = effective_stage_ids(rule)
        if eff_stages and stage_id is not None and stage_id not in eff_stages:
            continue

        ttype = rule.get("trigger_type")
        evaluation: Optional[Dict[str, Any]] = None
        if ttype == "numeric":
            if rule.get("scope_regions"):
                # Region-keyed (C-T7): threshold depends on region.
                threshold = (rule.get("scope_regions") or {}).get(region or "")
                if threshold is None:
                    threshold = rule.get("other_regions_gt")
                tmax = values.get("tmax_c")
                if threshold is None or tmax is None:
                    continue
                if not _compare(float(tmax), ">", float(threshold)):
                    continue
                evaluation = {"values": [{
                    "variable": "tmax_c", "op": ">", "threshold": threshold,
                    "unit": "°C", "actual": float(tmax),
                }]}
            else:
                evaluation = _eval_condition(rule, values)
                if evaluation is None:
                    continue
        elif ttype == "qualitative":
            if not stage_id or stage_id not in eff_stages:
                continue
        else:  # informational: never auto-matched
            continue

        source = rule.get("source") or {}
        matches.append({
            "id": rule.get("id"),
            "section": rule.get("section"),
            "crop": rule.get("crop"),
            "season": rule.get("season"),
            "stage_text": rule.get("stage_text"),
            "hazard": rule.get("hazard"),
            "trigger_type": ttype,
            "advice_en": rule.get("advice_en"),
            "advice_bn": rule.get("advice_bn"),
            "condition_values": (evaluation or {}).get("values", []),
            "source": dict(source),
            "source_doc": (
                f"{source.get('name', '')}"
                + (f" {source['url']}" if source.get("url") else "")
            ).strip(),
            "verified": bool(rule.get("verified")),
            "verified_by": rule.get("verified_by"),
            "enabled_note": rule.get("enabled_note"),
            "rulebook_version": version,
        })
    return matches
