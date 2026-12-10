"""
Crop season detection service.

Derives the cropping season from crop name and sowing date using a JSON config file.
Config: app/data/crop_season_config.json

The config header is marked "TO BE VERIFIED AGAINST THE BRRI/BARI CROP CALENDAR".
If a month is ambiguous (falls in multiple season ranges), returns all possible seasons
and lets the user choose. The user can always override the detected season.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any


CONFIG_PATH = Path(__file__).resolve().parent.parent / "data" / "crop_season_config.json"


@dataclass
class SeasonMatch:
    """Result of season detection."""
    season: str
    confidence: str  # "high" | "medium" | "ambiguous"
    alternatives: list[str]
    config_note: str


def _load_config() -> dict[str, Any]:
    """Load the crop season config from JSON file."""
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


_CONFIG = _load_config()
_CROPS_CONFIG = _CONFIG.get("crops", {})
_META_NOTE = _CONFIG.get("_meta", {}).get("note", "")


def derive_season(crop: str, sowing_date: date) -> SeasonMatch:
    """
    Derive the cropping season from crop name and sowing date.

    Args:
        crop: Crop name (e.g., "Rice", "Wheat", "Maize")
        sowing_date: Sowing date

    Returns:
        SeasonMatch with detected season, confidence, alternatives, and config note.
    """
    crop_key = crop.strip().title()
    crop_config = _CROPS_CONFIG.get(crop_key)

    if not crop_config:
        # Unknown crop - return default with low confidence
        return SeasonMatch(
            season="Unknown",
            confidence="low",
            alternatives=[],
            config_note=f"No config for crop '{crop}'. {_META_NOTE}",
        )

    month = sowing_date.month
    seasons = crop_config.get("seasons", {})
    default_season = crop_config.get("default_season", "Unknown")

    # Find all seasons where the sowing month matches
    matching_seasons = []
    for season_name, season_data in seasons.items():
        sowing_months = season_data.get("sowing_months", [])
        if month in sowing_months:
            matching_seasons.append(season_name)

    if len(matching_seasons) == 1:
        # Unique match
        return SeasonMatch(
            season=matching_seasons[0],
            confidence="high",
            alternatives=[],
            config_note=_META_NOTE,
        )
    elif len(matching_seasons) > 1:
        # Ambiguous - multiple seasons match this month
        return SeasonMatch(
            season=matching_seasons[0],  # First match as default
            confidence="ambiguous",
            alternatives=matching_seasons[1:],
            config_note=f"Month {month} matches multiple seasons for {crop_key}: {matching_seasons}. {_META_NOTE}",
        )
    else:
        # No match - return default season with medium confidence
        return SeasonMatch(
            season=default_season,
            confidence="medium",
            alternatives=list(seasons.keys()),
            config_note=f"Month {month} not in any defined range for {crop_key}. Using default '{default_season}'. {_META_NOTE}",
        )


def get_all_seasons_for_crop(crop: str) -> list[str]:
    """Get all possible seasons for a crop from config."""
    crop_key = crop.strip().title()
    crop_config = _CROPS_CONFIG.get(crop_key)
    if not crop_config:
        return []
    return list(crop_config.get("seasons", {}).keys())


def get_season_description(crop: str, season: str) -> str:
    """Get the description for a crop-season combination."""
    crop_key = crop.strip().title()
    crop_config = _CROPS_CONFIG.get(crop_key)
    if not crop_config:
        return ""
    seasons = crop_config.get("seasons", {})
    season_data = seasons.get(season)
    if not season_data:
        return ""
    return season_data.get("description", "")
