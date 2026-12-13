import os
import json
import logging
from email.utils import parsedate_to_datetime
from time import monotonic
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
FALLBACK_URL = "https://www.7timer.info/bin/api.pl"
FALLBACK_SOURCE = "7timer"
FALLBACK_CACHE_HOURS = 4
_open_meteo_retry_at = 0.0
_fallback_retry_at: dict[str, float] = {}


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


def _backoff_seconds(response) -> float:
    raw = getattr(response, "headers", {}).get("Retry-After", "")
    if raw:
        try:
            return max(60.0, float(int(raw)))
        except ValueError:
            try:
                when = parsedate_to_datetime(raw)
                return max(60.0, (when.astimezone(timezone.utc) - datetime.now(timezone.utc)).total_seconds())
            except (TypeError, ValueError, OverflowError):
                pass
    return 900.0


async def _temperature_fallback(region, latitude, longitude):
    # CIVILLIGHT publishes daily min/max; it does not provide reliable rain
    # amounts, humidity, wind speed, or a daily mean for this response.
    if monotonic() < _fallback_retry_at.get(region, 0.0):
        return []
    _fallback_retry_at[region] = monotonic() + 300
    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            response = await client.get(FALLBACK_URL, params={
                "lat": round(latitude, 4), "lon": round(longitude, 4),
                "product": "civillight", "output": "json",
            })
            # The provider may redirect its API wrapper to the CivicLight
            # endpoint. Allow a single HTTPS redirect to that exact endpoint.
            if response.status_code in (301, 302, 303, 307, 308):
                redirect = response.next_request
                if (
                    redirect is None
                    or redirect.url.scheme != "https"
                    or redirect.url.netloc != httpx.URL(FALLBACK_URL).netloc
                    or redirect.url.path != "/bin/civillight.php"
                ):
                    logger.warning("Weather backup returned an unexpected redirect for %s", region)
                    return []
                response = await client.send(redirect, follow_redirects=False)
            response.raise_for_status()
            payload = response.json()
        from app.services.dhaka_time import dhaka_today
        today = dhaka_today()
        days = {}
        for row in payload.get("dataseries", []):
            if not isinstance(row, dict):
                continue
            try:
                day = datetime.strptime(str(row["date"]), "%Y%m%d").date()
                high = float(row["temp2m"]["max"])
                low = float(row["temp2m"]["min"])
            except (KeyError, TypeError, ValueError):
                continue
            if 0 <= (day - today).days <= 7 and -80 <= low <= high <= 65:
                days[day.isoformat()] = {
                    "date": day.isoformat(), "temperature_max": high,
                    "temperature_min": low, "temperature_mean": None,
                    "precipitation_mm": None, "precipitation_probability": None,
                    "humidity_mean": None, "wind_speed_max": None,
                }
        return [days[key] for key in sorted(days)][:7]
    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
        logger.warning("Weather backup unavailable for %s: %s", region, getattr(getattr(exc, "response", None), "status_code", type(exc).__name__))
        return []


def _save_forecast(db, cached, region, lat, lon, daily, source, days, fetched):
    if db is None:
        return
    try:
        row = cached if cached is not None else WeatherForecastCache(region=region)
        row.forecast_data = _serialize_forecast(daily)
        row.fetched_at = fetched
        row.days = days
        row.latitude = lat
        row.longitude = lon
        row.source = source
        row.is_stale = 0
        if cached is None:
            db.add(row)
        db.commit()
    except Exception as exc:
        logger.warning("Failed to cache weather forecast for %s: %s", region, type(exc).__name__)
        db.rollback()


async def fetch_weather_forecast(
    region: str,
    days: Optional[int] = None,
    db: Optional[Session] = None,
) -> Dict[str, Any]:
    """
    Fetch 7-14 day weather forecast for a district from Open-Meteo.
    Returns cached data if available and not stale, otherwise fetches fresh data.
    """
    global _open_meteo_retry_at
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
    cached = None
    if db:
        cached = (
            db.query(WeatherForecastCache)
            .filter(WeatherForecastCache.region == canonical_region)
            .first()
        )
        if cached:
            age_hours = (_utcnow() - cached.fetched_at).total_seconds() / 3600
            is_backup = cached.source == FALLBACK_SOURCE
            cache_ok = cached.days >= forecast_days or (is_backup and cached.days > 0)
            max_age = FALLBACK_CACHE_HOURS if is_backup else cache_ttl_hours
            if age_hours <= max_age and cache_ok:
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

    rate_limited = monotonic() < _open_meteo_retry_at
    last_error = "HTTP 429" if rate_limited else None
    data = None
    for attempt in range(0 if rate_limited else MAX_RETRIES + 1):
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
            status = e.response.status_code
            last_error = f"HTTP {status}"
            logger.warning("Open-Meteo HTTP %s for %s", status, canonical_region)
            if status == 429:
                _open_meteo_retry_at = monotonic() + _backoff_seconds(e.response)
                rate_limited = True
                break
        except Exception as e:
            last_error = str(e)
            logger.warning(f"Open-Meteo error for {canonical_region} (attempt {attempt + 1}): {e}")
    if data is None:
        if rate_limited:
            fallback = await _temperature_fallback(canonical_region, lat, lon)
            if fallback:
                fetched = _utcnow()
                _save_forecast(db, cached, canonical_region, lat, lon, fallback,
                               FALLBACK_SOURCE, len(fallback), fetched)
                return {
                    "region": canonical_region, "available": True,
                    "daily": fallback[:forecast_days], "fetched_at": fetched.isoformat(),
                    "source": FALLBACK_SOURCE, "is_stale": False,
                }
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

    fetched = _utcnow()
    _save_forecast(db, cached, canonical_region, lat, lon, daily_forecast,
                   "open-meteo", forecast_days, fetched)
    return {
        "region": canonical_region,
        "available": True,
        "daily": daily_forecast,
        "fetched_at": _utcnow().isoformat(),
        "source": "open-meteo",
        "is_stale": False,
    }
