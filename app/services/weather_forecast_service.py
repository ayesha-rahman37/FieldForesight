import os
import json
import logging
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session

import httpx

from app.data.district_coordinates import CANONICAL_DISTRICT_COORDINATES, normalize_region_name
from app.models.weather_forecast_cache import WeatherForecastCache

logger = logging.getLogger(__name__)

OPEN_METEO_BASE_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_COMMERCIAL_BASE_URL = "https://customer.open-meteo.com/v1/forecast"

DAILY_VARIABLES = [
    "temperature_2m_max",
    "temperature_2m_min",
    "temperature_2m_mean",
    "precipitation_sum",
    "precipitation_probability_max",
    "relative_humidity_2m_mean",
    "wind_speed_10m_max",
]

HOURLY_HUMIDITY_VARIABLE = "relative_humidity_2m"

DEFAULT_FORECAST_DAYS = 14
DEFAULT_CACHE_TTL_HOURS = 2
MAX_STALE_HOURS = 6
REQUEST_TIMEOUT = 5.0
MAX_RETRIES = 1


def _get_env(key: str, default: str = "") -> str:
    return os.getenv(key, default).strip()


def _get_env_int(key: str, default: int) -> int:
    try:
        return int(_get_env(key, str(default)))
    except ValueError:
        return default


def _get_base_url() -> str:
    api_key = _get_env("OPEN_METEO_API_KEY")
    if api_key:
        return OPEN_METEO_COMMERCIAL_BASE_URL
    return OPEN_METEO_BASE_URL


def _get_forecast_days() -> int:
    return _get_env_int("WEATHER_FORECAST_DAYS", DEFAULT_FORECAST_DAYS)


def _get_cache_ttl_hours() -> int:
    return _get_env_int("WEATHER_CACHE_TTL_HOURS", DEFAULT_CACHE_TTL_HOURS)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _serialize_forecast(days_data: List[Dict[str, Any]]) -> str:
    return json.dumps(days_data, ensure_ascii=False)


def _deserialize_forecast(data: str) -> List[Dict[str, Any]]:
    return json.loads(data)


def _aggregate_hourly_humidity(hourly_data: Dict[str, Any]) -> List[float]:
    """Aggregate hourly relative humidity to daily mean values."""
    humidity_values = hourly_data.get("relative_humidity_2m", [])
    timestamps = hourly_data.get("time", [])
    if not humidity_values or not timestamps:
        return []

    daily_humidity: Dict[str, List[float]] = {}
    for ts, hum in zip(timestamps, humidity_values):
        date_str = ts.split("T")[0]
        daily_humidity.setdefault(date_str, []).append(hum)

    sorted_dates = sorted(daily_humidity.keys())
    return [sum(daily_humidity[d]) / len(daily_humidity[d]) for d in sorted_dates]


async def fetch_weather_forecast(
    region: str,
    days: Optional[int] = None,
    db: Optional[Session] = None,
) -> Dict[str, Any]:
    """
    Fetch 7-14 day weather forecast for a district from Open-Meteo.
    Returns cached data if available and not stale, otherwise fetches fresh data.
    """
    canonical_region = normalize_region_name(region)
    coords = CANONICAL_DISTRICT_COORDINATES.get(canonical_region)

    if not coords:
        return {
            "region": canonical_region,
            "available": False,
            "error": f"Unknown region: {region}",
            "daily": [],
            "fetched_at": _utcnow().isoformat(),
            "source": "open-meteo",
            "is_stale": False,
        }

    lat, lon = coords
    forecast_days = days or _get_forecast_days()
    cache_ttl_hours = _get_cache_ttl_hours()

    # Try to get cached data first
    if db:
        cached = (
            db.query(WeatherForecastCache)
            .filter(WeatherForecastCache.region == canonical_region)
            .first()
        )
        if cached:
            age_hours = (_utcnow() - cached.fetched_at).total_seconds() / 3600
            if age_hours <= cache_ttl_hours and cached.days >= forecast_days:
                # Fresh cache hit
                return {
                    "region": canonical_region,
                    "available": True,
                    "daily": _deserialize_forecast(cached.forecast_data)[:forecast_days],
                    "fetched_at": cached.fetched_at.isoformat(),
                    "source": cached.source,
                    "is_stale": False,
                }
            elif age_hours <= MAX_STALE_HOURS and cached.days >= forecast_days:
                # Stale but usable - return it but mark as stale
                logger.info(f"Returning stale weather cache for {canonical_region} (age: {age_hours:.1f}h)")
                return {
                    "region": canonical_region,
                    "available": True,
                    "daily": _deserialize_forecast(cached.forecast_data)[:forecast_days],
                    "fetched_at": cached.fetched_at.isoformat(),
                    "source": cached.source,
                    "is_stale": True,
                }

    # Fetch fresh data from Open-Meteo
    base_url = _get_base_url()
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": ",".join(DAILY_VARIABLES),
        "hourly": HOURLY_HUMIDITY_VARIABLE,
        "forecast_days": forecast_days,
        "timezone": "Asia/Dhaka",
    }

    api_key = _get_env("OPEN_METEO_API_KEY")
    if api_key:
        params["apikey"] = api_key

    last_error = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
                response = await client.get(base_url, params=params)
                response.raise_for_status()
                data = response.json()
            break
        except httpx.TimeoutException as e:
            last_error = f"Timeout after {REQUEST_TIMEOUT}s"
            logger.warning(f"Open-Meteo timeout for {canonical_region} (attempt {attempt + 1}): {e}")
        except httpx.HTTPStatusError as e:
            last_error = f"HTTP {e.response.status_code}"
            logger.warning(f"Open-Meteo HTTP error for {canonical_region} (attempt {attempt + 1}): {e}")
        except Exception as e:
            last_error = str(e)
            logger.warning(f"Open-Meteo error for {canonical_region} (attempt {attempt + 1}): {e}")
    else:
        # All retries failed - try to return stale cache if available
        if db:
            cached = (
                db.query(WeatherForecastCache)
                .filter(WeatherForecastCache.region == canonical_region)
                .first()
            )
            if cached:
                age_hours = (_utcnow() - cached.fetched_at).total_seconds() / 3600
                if age_hours <= MAX_STALE_HOURS:
                    return {
                        "region": canonical_region,
                        "available": True,
                        "daily": _deserialize_forecast(cached.forecast_data)[:forecast_days],
                        "fetched_at": cached.fetched_at.isoformat(),
                        "source": cached.source,
                        "is_stale": True,
                    }

        return {
            "region": canonical_region,
            "available": False,
            "error": f"Weather forecast unavailable: {last_error}",
            "daily": [],
            "fetched_at": _utcnow().isoformat(),
            "source": "open-meteo",
            "is_stale": False,
        }

    # Process the response
    daily = data.get("daily", {})
    hourly = data.get("hourly", {})

    # Aggregate humidity from hourly if daily not available
    daily_humidity = daily.get("relative_humidity_2m_mean", [])
    if not daily_humidity or all(v is None for v in daily_humidity):
        daily_humidity = _aggregate_hourly_humidity(hourly)

    # Build daily forecast objects
    dates = daily.get("time", [])
    tmax = daily.get("temperature_2m_max", [])
    tmin = daily.get("temperature_2m_min", [])
    tmean = daily.get("temperature_2m_mean", [])
    precip = daily.get("precipitation_sum", [])
    precip_prob = daily.get("precipitation_probability_max", [])
    wind = daily.get("wind_speed_10m_max", [])

    daily_forecast = []
    for i, date_str in enumerate(dates):
        day_data = {
            "date": date_str,
            "temperature_max": round(tmax[i], 1) if i < len(tmax) and tmax[i] is not None else None,
            "temperature_min": round(tmin[i], 1) if i < len(tmin) and tmin[i] is not None else None,
            "temperature_mean": round(tmean[i], 1) if i < len(tmean) and tmean[i] is not None else None,
            "precipitation_mm": round(precip[i], 1) if i < len(precip) and precip[i] is not None else None,
            "precipitation_probability": round(precip_prob[i]) if i < len(precip_prob) and precip_prob[i] is not None else None,
            "humidity_mean": round(daily_humidity[i], 1) if i < len(daily_humidity) and daily_humidity[i] is not None else None,
            "wind_speed_max": round(wind[i], 1) if i < len(wind) and wind[i] is not None else None,
        }
        daily_forecast.append(day_data)

    # Save to cache
    if db:
        try:
            if cached:
                cached.forecast_data = _serialize_forecast(daily_forecast)
                cached.fetched_at = _utcnow()
                cached.days = forecast_days
                cached.latitude = lat
                cached.longitude = lon
                cached.source = "open-meteo"
                cached.is_stale = 0
            else:
                cached = WeatherForecastCache(
                    region=canonical_region,
                    latitude=lat,
                    longitude=lon,
                    forecast_data=_serialize_forecast(daily_forecast),
                    fetched_at=_utcnow(),
                    source="open-meteo",
                    is_stale=0,
                    days=forecast_days,
                )
                db.add(cached)
            db.commit()
        except Exception as e:
            logger.warning(f"Failed to cache weather forecast for {canonical_region}: {e}")
            db.rollback()

    return {
        "region": canonical_region,
        "available": True,
        "daily": daily_forecast,
        "fetched_at": _utcnow().isoformat(),
        "source": "open-meteo",
        "is_stale": False,
    }