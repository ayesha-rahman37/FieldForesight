"""
Haor early-harvest alert service.

Compares a user's active crop plan expected_harvest_date against the
Haor flash-flood risk window and emits a bilingual alert when the harvest
date falls inside or near the window.

Config: app/data/haor_flood_rules.json
All values verified=false until confirmed by a DAE officer or agronomist.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Optional
from zoneinfo import ZoneInfo

DHAKA_TZ = ZoneInfo("Asia/Dhaka")

CONFIG_PATH = "app/data/haor_flood_rules.json"


@dataclass
class HaorAlert:
    """Result of Haor alert evaluation."""

    level: str  # "high" | "medium" | "none"
    title_bn: str
    title_en: str
    description_bn: str
    description_en: str
    reason_bn: str
    reason_en: str
    action_bn: str
    action_en: str
    source_doc: str
    verified: bool
    category: str = "climate"


def _load_config() -> dict[str, Any]:
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


_CONFIG = _load_config()
_HAOR_DISTRICTS = _CONFIG.get("haor_districts", {}).get("value", [])
_FLOOD_WINDOW = _CONFIG.get("flood_risk_window", {})
_APPLICABLE_CROPS = _CONFIG.get("applicable_crops", {}).get("value", [])
_APPLICABLE_SEASONS = _CONFIG.get("applicable_seasons", {}).get("value", [])
_CAUTION_DAYS = _CONFIG.get("caution_days_before_window", {}).get("value")
_HEAVY_RAIN_THRESHOLD = _CONFIG.get("heavy_rain_threshold_mm", {}).get("value")
_ADVICE = _CONFIG.get("advice", {})
_SOURCE_DOC = _CONFIG.get("_meta", {}).get("source_doc", "")
_CONFIG_VERIFIED = _CONFIG.get("_meta", {}).get("verified", False)


def _to_bangla_digits(n: int) -> str:
    """Convert an integer to Bangla digits."""
    bangla_digits = "০১২৩৪৫৬৭৮৯"
    return "".join(bangla_digits[int(d)] for d in str(n))


def _format_date_bangla(d: date) -> str:
    """Format a date as Bangla: '১০ এপ্রিল'."""
    month_names_bn = {
        1: "জানুয়ারি",
        2: "ফেব্রুয়ারি",
        3: "মার্চ",
        4: "এপ্রিল",
        5: "মে",
        6: "জুন",
        7: "জুলাই",
        8: "অগাস্ট",
        9: "সেপ্টেম্বর",
        10: "অক্টোবর",
        11: "নভেম্বর",
        12: "ডিসেম্বর",
    }
    return f"{_to_bangla_digits(d.day)} {month_names_bn[d.month]}"


def _parse_month_day(md: str) -> tuple[int, int]:
    """Parse 'MM-DD' into (month, day)."""
    parts = md.split("-")
    return int(parts[0]), int(parts[1])


def _window_for_year(year: int) -> tuple[date, date]:
    """Get the flood risk window (start, end) for a given year."""
    start_m, start_d = _parse_month_day(_FLOOD_WINDOW["start_month_day"])
    end_m, end_d = _parse_month_day(_FLOOD_WINDOW["end_month_day"])
    return date(year, start_m, start_d), date(year, end_m, end_d)


def _forecast_has_heavy_rain(forecast: Optional[dict]) -> bool:
    """Check if the forecast shows precipitation at or above the threshold."""
    if _HEAVY_RAIN_THRESHOLD is None or not forecast:
        return False
    daily = forecast.get("daily", [])
    for day in daily:
        precip = day.get("precipitation_mm")
        if precip is not None and precip >= _HEAVY_RAIN_THRESHOLD:
            return True
    return False


def evaluate_haor_alert(
    crop_plan: Optional[dict],
    forecast: Optional[dict] = None,
) -> Optional[HaorAlert]:
    """
    Evaluate whether a Haor early-harvest alert should be raised.

    Args:
        crop_plan: dict with keys crop, season, district, expected_harvest_date
        forecast: optional weather forecast dict with daily precipitation

    Returns:
        HaorAlert if an alert should be raised, None otherwise.
    """
    if not crop_plan:
        return None

    district = crop_plan.get("district", "")
    crop = crop_plan.get("crop", "")
    season = crop_plan.get("season", "")
    expected_harvest = crop_plan.get("expected_harvest_date")

    if not expected_harvest:
        return None

    if isinstance(expected_harvest, str):
        try:
            expected_harvest = date.fromisoformat(expected_harvest)
        except ValueError:
            return None

    # 1. District must be in Haor list
    if district not in _HAOR_DISTRICTS:
        return None

    # 2. Crop and season must match
    if crop not in _APPLICABLE_CROPS or season not in _APPLICABLE_SEASONS:
        return None

    # 3. Config window values must be present
    if not _FLOOD_WINDOW.get("start_month_day") or not _FLOOD_WINDOW.get("end_month_day"):
        return None

    # 4. Determine the flood window year from the expected harvest date
    window_start, window_end = _window_for_year(expected_harvest.year)

    # 5. Compare harvest date with window
    level: Optional[str] = None
    reason_bn = ""
    reason_en = ""

    if window_start <= expected_harvest <= window_end:
        level = "high"
        reason_bn = (
            f"আনুমানিক ফসল কাটা {_format_date_bangla(expected_harvest)}, "
            f"যা আকস্মিক বন্যার ঝুঁকির সময়ের মধ্যে পড়ছে।"
        )
        reason_en = (
            f"Estimated harvest on {expected_harvest.strftime('%d %b')}, "
            f"falls inside the flash-flood risk window "
            f"({window_start.strftime('%d %b')}–{window_end.strftime('%d %b')})."
        )
    elif _CAUTION_DAYS is not None:
        days_before = (window_start - expected_harvest).days
        if 0 < days_before <= _CAUTION_DAYS:
            level = "medium"
            caution_bn = _to_bangla_digits(_CAUTION_DAYS)
            reason_bn = (
                f"আনুমানিক ফসল কাটা {_format_date_bangla(expected_harvest)}, "
                f"যা আকস্মিক বন্যার ঝুঁকির সময়ের {caution_bn} দিন আগে পড়ছে।"
            )
            reason_en = (
                f"Estimated harvest on {expected_harvest.strftime('%d %b')}, "
                f"{_CAUTION_DAYS} days before the flash-flood risk window "
                f"starts ({window_start.strftime('%d %b')})."
            )
        else:
            return None
    else:
        return None

    # 6. Forecast escalation: heavy rain raises the level
    heavy_rain = _forecast_has_heavy_rain(forecast)
    if heavy_rain and level == "medium":
        level = "high"
        reason_en += " Heavier rain possibility (ভারী বৃষ্টির সম্ভাবনা) raises the alert level."

    # 7. Build the alert
    if level == "high":
        title_bn = "হাওর অঞ্চলে আগাম বন্যার উঁচু সম্ভাবনা"
        title_en = "High possibility of early Haor flash flood"
    else:
        title_bn = "হাওর অঞ্চলে আগাম বন্যার সতর্কতা"
        title_en = "Caution: possible early Haor flash flood"

    description_bn = (
        f"{_ADVICE.get('bn', '')} "
        f"এটি একটি সম্ভাবনা মাত্র, নিশ্চিত নয়।"
    )
    description_en = (
        f"{_ADVICE.get('en', '')} "
        f"This is a possibility, not a certainty."
    )

    return HaorAlert(
        level=level,
        title_bn=title_bn,
        title_en=title_en,
        description_bn=description_bn,
        description_en=description_en,
        reason_bn=reason_bn,
        reason_en=reason_en,
        action_bn=_ADVICE.get("bn", ""),
        action_en=_ADVICE.get("en", ""),
        source_doc=_SOURCE_DOC,
        verified=_CONFIG_VERIFIED,
        category="climate",
    )