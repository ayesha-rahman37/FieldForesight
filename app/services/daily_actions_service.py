"""Today's Actions service.

Decides what a farmer should do or avoid in the next few days from
(1) the user's active crop plan and (2) the district weather forecast
(existing forecast service output).

Rules are NOT hardcoded here:
- Decision structure and thresholds live in app/data/action_rules.json.
- Every threshold in that file is copied from docs/rule-config.md, which
  is also loaded into Neo4j as (:Rule) nodes. At runtime this service
  fetches rule source/enabled/verified from Neo4j first and falls back
  to parsing docs/rule-config.md when the graph is unavailable.
- A rule with any null required value, or whose referenced rule-config
  rule is disabled, is DISABLED and never triggers.

Wording always uses possibility ("সম্ভাবনা" / "possibility"), never
certainty about future weather.
"""

from __future__ import annotations

import json
import logging
import os
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.services.dhaka_time import dhaka_today
from app.services.risk_service import HAOR_FLOOD_REGIONS

logger = logging.getLogger(__name__)

_SERVICE_DIR = Path(__file__).resolve().parent
ACTION_RULES_PATH = _SERVICE_DIR.parent / "data" / "action_rules.json"

FORECAST_UNAVAILABLE_BN = "পূর্বাভাস এখন পাওয়া যাচ্ছে না"
FORECAST_UNAVAILABLE_EN = "Forecast is currently unavailable"
NO_PLAN_BN = "পরামর্শ পেতে বপনের তারিখ যোগ করুন"
NO_PLAN_EN = "Add your sowing date to get advice"

_VARIABLE_LABELS = {
    "precipitation_mm": ("বৃষ্টিপাত", "rainfall"),
    "precipitation_probability": ("বৃষ্টির সম্ভাবনা", "rain possibility"),
    "temperature_max": ("সর্বোচ্চ তাপমাত্রা", "maximum temperature"),
    "temperature_min": ("সর্বনিম্ন তাপমাত্রা", "minimum temperature"),
    "humidity_mean": ("আর্দ্রতা", "humidity"),
    "wind_speed_max": ("বাতাসের গতি", "wind speed"),
}

_UNIT_SUFFIX = {
    "precipitation_mm": " mm",
    "temperature_max": "°C",
    "temperature_min": "°C",
    "humidity_mean": "%",
    "wind_speed_max": " km/h",
}

_RULE_ID_RE = re.compile(r"^[A-Z]-[A-Z0-9]+$")


# ---------------------------------------------------------------------------
# Rule loading: Neo4j first, docs/rule-config.md fallback
# ---------------------------------------------------------------------------
def _md_candidates() -> List[Path]:
    return [
        _SERVICE_DIR.parents[1] / "docs" / "rule-config.md",
        Path.cwd() / "docs" / "rule-config.md",
        _SERVICE_DIR.parent.parent / "docs" / "rule-config.md",
    ]


def load_md_rules(path: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """Parse docs/rule-config.md tables into {rule_id: meta}."""
    candidates = [path] if path else _md_candidates()
    md_path = next((p for p in candidates if p and Path(p).exists()), None)
    if md_path is None:
        logger.warning("rule-config.md not found in %s", candidates)
        return {}

    rules: Dict[str, Dict[str, Any]] = {}
    for line in Path(md_path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 6 or not _RULE_ID_RE.match(cells[0]):
            continue
        flag_cell = cells[5].lower()
        enabled = flag_cell.startswith("true")
        verified = False
        if "/" in flag_cell:
            verified = flag_cell.split("/", 1)[1].strip().startswith("true")
        source_cell = cells[4]
        source_name, _, source_url = source_cell.partition(" — ")
        rules[cells[0]] = {
            "rule_id": cells[0],
            "crop_season_stage": cells[1],
            "condition_text": cells[2],
            "advice": cells[3],
            "source_name": source_name.strip(),
            "source_url": source_url.strip(),
            "enabled": enabled,
            "verified": verified,
        }
    return rules


def load_graph_rules() -> Optional[Dict[str, Dict[str, Any]]]:
    """Fetch (:Rule) nodes from Neo4j. Returns None if unavailable/empty."""
    password = os.environ.get("NEO4J_PASSWORD", "")
    if not password:
        return None
    try:
        from neo4j import GraphDatabase
    except Exception:  # pragma: no cover - driver missing in some envs
        return None

    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("NEO4J_USER", "neo4j")
    try:
        driver = GraphDatabase.driver(uri, auth=(user, password))
        with driver.session() as session:
            rows = session.run(
                "MATCH (r:Rule) RETURN r.rule_id AS rule_id, r.crop AS crop, "
                "r.season AS season, r.growth_stage AS growth_stage, "
                "r.condition_text AS condition_text, r.advice AS advice, "
                "r.source_name AS source_name, r.source_url AS source_url, "
                "r.enabled AS enabled, r.verified AS verified, "
                "r.flag_note AS flag_note"
            )
            rules = {
                row["rule_id"]: {
                    "rule_id": row["rule_id"],
                    "crop_season_stage": f"{row['crop']} / {row['season']} / {row['growth_stage']}",
                    "condition_text": row["condition_text"],
                    "advice": row["advice"],
                    "source_name": row["source_name"] or "",
                    "source_url": row["source_url"] or "",
                    "enabled": bool(row["enabled"]),
                    "verified": bool(row["verified"]),
                    "flag_note": row["flag_note"] or "",
                }
                for row in rows
                if row["rule_id"]
            }
        driver.close()
    except Exception as exc:  # graph unavailable -> md fallback
        logger.warning("Neo4j rule load failed, falling back to rule-config.md: %s", exc)
        return None
    return rules or None


def get_rule_meta() -> Tuple[Dict[str, Dict[str, Any]], str]:
    graph = load_graph_rules()
    if graph:
        return graph, "Neo4j"
    return load_md_rules(), "docs/rule-config.md"


def load_action_rules(path: Optional[Path] = None) -> List[Dict[str, Any]]:
    config_path = Path(path) if path else ACTION_RULES_PATH
    data = json.loads(Path(config_path).read_text(encoding="utf-8"))
    return list(data.get("rules", []))


# ---------------------------------------------------------------------------
# Rule enable/disable + applicability
# ---------------------------------------------------------------------------
def _refs_for(rule: Dict[str, Any], crop: Optional[str]) -> List[str]:
    by_crop = rule.get("rule_refs_by_crop") or {}
    if by_crop:
        if crop and crop.lower() in by_crop:
            return [by_crop[crop.lower()]]
        if crop:
            return []
        return list(by_crop.values())
    return list(rule.get("rule_refs") or [])


def _condition_disabled(condition: Dict[str, Any]) -> bool:
    if condition.get("value") is None:
        return True
    if condition.get("days_required", False) and condition.get("days") is None:
        return True
    return False


def rule_disabled_global(rule: Dict[str, Any], meta: Dict[str, Dict[str, Any]]) -> bool:
    """Disabled irrespective of crop (for enabled/disabled counts)."""
    if any(_condition_disabled(c) for c in rule.get("conditions", [])):
        return True
    refs = _refs_for(rule, None)
    if not refs:
        return True
    if rule.get("rule_refs_by_crop"):
        # Per-crop rule: globally disabled only if every ref is disabled.
        if all(not meta.get(ref, {}).get("enabled") for ref in refs):
            return True
        return False
    return any(not meta.get(ref, {}).get("enabled") for ref in refs)


def _rule_disabled_for_crop(
    rule: Dict[str, Any], meta: Dict[str, Dict[str, Any]], crop: Optional[str]
) -> bool:
    if any(_condition_disabled(c) for c in rule.get("conditions", [])):
        return True
    refs = _refs_for(rule, crop)
    if not refs:
        return True
    return any(not meta.get(ref, {}).get("enabled") for ref in refs)


def _crop_matches(rule: Dict[str, Any], plan_crop: Optional[str]) -> bool:
    rule_crop = str(rule.get("crop") or "all").lower()
    if rule_crop == "all":
        return True
    if rule.get("rule_refs_by_crop"):
        return bool(plan_crop) and plan_crop.lower() in rule["rule_refs_by_crop"]
    return bool(plan_crop) and plan_crop.lower() == rule_crop


def _season_matches(rule: Dict[str, Any], plan_season: Optional[str]) -> bool:
    season = rule.get("season")
    if not season:
        return True
    if not plan_season:
        return False
    values = season if isinstance(season, list) else [season]
    return plan_season.strip().lower() in {str(v).strip().lower() for v in values}


# ---------------------------------------------------------------------------
# Plan / forecast normalization
# ---------------------------------------------------------------------------
def _get(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _as_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _compare(value: float, comparison: str, threshold: float) -> bool:
    if comparison in (">", "gt"):
        return value > threshold
    if comparison in (">=", "ge"):
        return value >= threshold
    if comparison in ("<", "lt"):
        return value < threshold
    if comparison in ("<=", "le"):
        return value <= threshold
    if comparison in ("==", "="):
        return value == threshold
    return False


def _eval_condition(
    condition: Dict[str, Any],
    plan: Dict[str, Any],
    forecast_days: List[Dict[str, Any]],
    today: date,
) -> Tuple[bool, List[Dict[str, Any]]]:
    variable = condition.get("variable")
    comparison = condition.get("comparison")
    threshold = condition.get("value")

    if variable == "harvested_at":
        return (plan["harvested_at"] is not None), []
    if variable == "date_mmdd":
        if not isinstance(threshold, str) or ".." not in threshold:
            return False, []
        start, end = (part.strip() for part in threshold.split("..", 1))
        return start <= today.strftime("%m-%d") <= end, []

    days_window = condition.get("days")
    window = forecast_days[: int(days_window)] if days_window else forecast_days
    evidence: List[Dict[str, Any]] = []
    for day in window:
        raw = day.get(variable)
        if raw is None:
            continue
        try:
            numeric = float(raw)
        except (TypeError, ValueError):
            continue
        if _compare(numeric, comparison, float(threshold)):
            evidence.append({"date": day.get("date"), variable: numeric})
            # Keep the full day values for the why-line (e.g. rain probability).
            evidence[-1]["_day"] = day
    return bool(evidence), evidence


_BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
_BN_WEEKDAYS = ["সোমবার", "মঙ্গলবার", "বুধবার", "বৃহস্পতিবার", "শুক্রবার", "শনিবার", "রবিবার"]
_EN_WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_BN_MONTHS = [
    "জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন",
    "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর",
]
_EN_MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]
_CMP_WORDS_BN = {">": "এর বেশি", ">=": "বা তার বেশি", "<": "এর কম", "<=": "বা তার কম", "==": ""}
_CMP_WORDS_EN = {">": "above", ">=": "or above", "<": "below", "<=": "or below", "==": ""}


def _fmt_num(value: Any) -> str:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return str(value)
    return str(int(numeric)) if numeric == int(numeric) else ("%g" % numeric)


def _bn_digits(text: str) -> str:
    return text.translate(_BN_DIGITS)


def _date_label(iso_date: Any, lang: str) -> str:
    parsed = _as_date(iso_date)
    if parsed is None:
        return str(iso_date or "")
    if lang == "bn":
        return f"{_BN_WEEKDAYS[parsed.weekday()]} {_bn_digits(str(parsed.day))} {_BN_MONTHS[parsed.month - 1]}"
    return f"{_EN_WEEKDAYS[parsed.weekday()]} {parsed.day} {_EN_MONTHS[parsed.month - 1]}"


def _why_line(
    rule: Dict[str, Any],
    matched: List[Tuple[Dict[str, Any], List[Dict[str, Any]]]],
) -> Tuple[str, str]:
    """Template why-line: local weekday + date, value with unit, and the
    threshold in plain words. No ISO dates, no comparison symbols."""
    bn_parts: List[str] = []
    en_parts: List[str] = []
    for condition, evidence in matched:
        if not evidence:
            continue
        variable = condition.get("variable")
        first = evidence[0]
        day = first.get("_day") or {}
        when_bn = _date_label(first.get("date"), "bn")
        when_en = _date_label(first.get("date"), "en")
        if variable == "precipitation_mm":
            prob = day.get("precipitation_probability")
            mm = _fmt_num(first[variable])
            if prob is not None:
                bn_parts.append(f"{when_bn}: বৃষ্টির সম্ভাবনা {_bn_digits(_fmt_num(prob))}% (বৃষ্টিপাত {_bn_digits(mm)} mm)")
                en_parts.append(f"{when_en}: rain possibility {_fmt_num(prob)}% (rainfall {mm} mm)")
            else:
                bn_parts.append(f"{when_bn}: বৃষ্টিপাতের সম্ভাবনা ({_bn_digits(mm)} mm)")
                en_parts.append(f"{when_en}: rainfall possibility ({mm} mm)")
            continue
        label_bn, label_en = _VARIABLE_LABELS.get(variable, (variable, variable))
        suffix = _UNIT_SUFFIX.get(variable, "")
        value_text = _fmt_num(first[variable])
        threshold_text = _fmt_num(condition.get("value"))
        cmp_bn = _CMP_WORDS_BN.get(str(condition.get("comparison")), "")
        cmp_en = _CMP_WORDS_EN.get(str(condition.get("comparison")), "")
        bn_parts.append(
            f"{when_bn}: {label_bn} {_bn_digits(value_text)}{suffix} "
            f"(সীমা {_bn_digits(threshold_text)}{suffix} {cmp_bn})".strip()
        )
        en_parts.append(
            f"{when_en}: {label_en} {value_text}{suffix} (limit {threshold_text}{suffix} {cmp_en})".strip()
        )
    return "; ".join(bn_parts), "; ".join(en_parts)


# ---------------------------------------------------------------------------
# Stage-timing judgement flags, trigger descriptions, text audit
# ---------------------------------------------------------------------------
def is_judgement_stage_timing(rule: Dict[str, Any]) -> bool:
    """True when a rule claims a growth stage but has no sourced stage timing.

    Such rules must not appear in the live Today's Actions list; they are
    shown only in the collapsed "Good to know" section.
    """
    if not rule.get("applicable_stage"):
        return False
    if rule.get("stage_timing_sourced") is False:
        return True
    return "stage_timing_source" in rule and rule.get("stage_timing_source") is None


def action_section(rule: Dict[str, Any]) -> str:
    return "good_to_know" if is_judgement_stage_timing(rule) else "main"


def trigger_description(rule: Dict[str, Any]) -> str:
    """Human-readable trigger for logs/exports (not shown as advice)."""
    parts: List[str] = []
    for condition in rule.get("conditions", []):
        variable = condition.get("variable")
        comparison = condition.get("comparison")
        value = condition.get("value")
        days = condition.get("days")
        if variable == "precipitation_mm" and value == 0:
            parts.append("any precipitation in the forecast; threshold not sourced")
        elif variable == "harvested_at":
            parts.append("harvested_at is set (non-weather reminder)")
        elif variable == "date_mmdd":
            parts.append(f"date in window {value}")
        elif value is None:
            parts.append(f"{variable} {comparison} null (not sourced)")
        else:
            text = f"{variable} {comparison} {value}"
            if days:
                text += f" within {days}d"
            parts.append(text)
    joiner = " OR " if rule.get("logic") == "any" else " AND "
    return joiner.join(parts)


_WEAK_VERBS = ("monitor", "inspect", "observe", "watch", "keep an eye", "look at the field")
_STRONG_VERBS = (
    "apply", "cover", "collect", "store", "harvest", "drain", "irrigate",
    "spray", "postpone", "stop", "do not", "avoid", "plan", "thresh",
    "dry", "check that", "checking",
)
_CONDITIONAL_MARKERS = ("when ", "if ", "while ")


def advice_needs_text_fix(advice_en: str) -> Optional[str]:
    """Audit heuristic: condition-only advice with no concrete action verb."""
    text = (advice_en or "").lower()
    if not text:
        return "advice text is empty"
    has_weak = any(verb in text for verb in _WEAK_VERBS)
    has_strong = any(verb in text for verb in _STRONG_VERBS)
    has_conditional = any(marker in text for marker in _CONDITIONAL_MARKERS)
    if has_weak and not has_strong:
        return "advice is only a generic observation verb (monitor/inspect/observe) with no concrete action"
    if has_conditional and not has_strong:
        return "advice is only a condition with no action verb"
    return None


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------
def build_daily_actions(
    plan: Any,
    forecast: Optional[Dict[str, Any]],
    today: Optional[date] = None,
    meta: Optional[Dict[str, Dict[str, Any]]] = None,
    meta_source: str = "docs/rule-config.md",
    action_rules: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Build Today's Actions for one crop plan + district forecast.

    plan: dict / CropPlan / namespace with crop, season, district,
          sowing_date, expected_harvest_date, harvested_at.
    forecast: dict as returned by weather_forecast_service
          ({available, daily: [{date, temperature_max, ...}], fetched_at})
          or None when unavailable.
    """
    today = today or dhaka_today()
    meta = meta if meta is not None else get_rule_meta()[0]
    rules = action_rules if action_rules is not None else load_action_rules()

    enabled_count = sum(1 for r in rules if not rule_disabled_global(r, meta))
    counts = {
        "rules_enabled_count": enabled_count,
        "rules_disabled_count": len(rules) - enabled_count,
    }

    if plan is None:
        return {
            "actions": [],
            "forecast_available": False,
            "fetched_at": None,
            "message_bn": NO_PLAN_BN,
            "message_en": NO_PLAN_EN,
            **counts,
        }

    plan_norm = {
        "crop": _get(plan, "crop"),
        "season": _get(plan, "season"),
        "district": _get(plan, "district"),
        "sowing_date": _as_date(_get(plan, "sowing_date")),
        "expected_harvest_date": _as_date(_get(plan, "expected_harvest_date")),
        "harvested_at": _as_date(_get(plan, "harvested_at")),
    }
    harvested = plan_norm["harvested_at"] is not None
    exp_harvest = plan_norm["expected_harvest_date"]
    harvest_due = exp_harvest is not None and exp_harvest <= today

    forecast_available = bool(
        forecast and forecast.get("available") and forecast.get("daily")
    )
    forecast_days = list(forecast.get("daily") or []) if forecast_available else []
    fetched_at = forecast.get("fetched_at") if forecast else None

    actions: List[Dict[str, Any]] = []
    for rule in rules:
        crop = plan_norm["crop"]
        if not _crop_matches(rule, crop) or not _season_matches(rule, plan_norm["season"]):
            continue
        if rule.get("haor_only"):
            district = (plan_norm["district"] or "").strip().lower()
            if district not in {r.lower() for r in HAOR_FLOOD_REGIONS}:
                continue
        if _rule_disabled_for_crop(rule, meta, crop):
            continue
        if rule.get("requires_harvested") and not harvested:
            continue
        if rule.get("requires_harvest_due") and (harvested or not harvest_due):
            continue
        if rule.get("category") == "input_waste" and harvested:
            continue
        if rule.get("category") == "post_harvest" and not rule.get("requires_harvested"):
            if harvested:
                continue

        is_non_weather = bool(rule.get("non_weather"))
        if not forecast_available and not is_non_weather:
            continue

        matched: List[Tuple[Dict[str, Any], List[Dict[str, Any]]]] = []
        results: List[bool] = []
        for condition in rule.get("conditions", []):
            ok, evidence = _eval_condition(condition, plan_norm, forecast_days, today)
            results.append(ok)
            if ok:
                matched.append((condition, evidence))
        triggered = all(results) if rule.get("logic") == "all" else any(results)
        if not triggered:
            continue

        refs = _refs_for(rule, crop)
        source_parts = []
        verified_all = True
        for ref in refs:
            ref_meta = meta.get(ref, {})
            label = f"{meta_source} Rule {ref}"
            if ref_meta.get("source_name"):
                label += f" ({ref_meta['source_name']})"
            if ref_meta.get("source_url"):
                label += f" {ref_meta['source_url']}"
            source_parts.append(label)
            verified_all = verified_all and bool(ref_meta.get("verified"))
        why_bn, why_en = _why_line(rule, matched)

        evidence_clean = []
        for condition, evidence in matched:
            variable = condition.get("variable")
            for item in evidence:
                evidence_clean.append(
                    {
                        "date": item.get("date"),
                        "variable": variable,
                        "value": item.get(variable),
                        "comparison": condition.get("comparison"),
                        "threshold": condition.get("value"),
                    }
                )

        # Stage-tied rules without sourced stage timing (judgement flags)
        # go only to the collapsed "Good to know" section, never the
        # live Today's Actions list.
        section = action_section(rule)
        actions.append(
            {
                "id": rule["id"],
                "section": section,
                "category": rule.get("category"),
                "title_bn": rule.get("title_bn"),
                "title_en": rule.get("title_en"),
                "advice_bn": rule.get("advice_bn"),
                "advice_en": rule.get("advice_en"),
                "why_bn": why_bn or None,
                "why_en": why_en or None,
                "priority": rule.get("priority", 0),
                "forecast_evidence": evidence_clean,
                "trigger_dates": sorted({e["date"] for e in evidence_clean if e.get("date")}),
                "source_doc": "; ".join(source_parts),
                "verified": verified_all,
                "verified_by": None,
            }
        )

    actions.sort(key=lambda a: (-(a.get("priority") or 0), a.get("id") or ""))

    message_bn = message_en = None
    if not forecast_available:
        message_bn, message_en = FORECAST_UNAVAILABLE_BN, FORECAST_UNAVAILABLE_EN

    return {
        "actions": actions,
        "forecast_available": forecast_available,
        "fetched_at": fetched_at,
        "message_bn": message_bn,
        "message_en": message_en,
        **counts,
    }
