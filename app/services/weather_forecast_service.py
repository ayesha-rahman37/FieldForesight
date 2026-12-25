import os
import json
import logging
from email.utils import parsedate_to_datetime
from time import monotonic
from datetime import date, datetime, timezone, timedelta
from math import isfinite
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session

import httpx

from app.data.district_coordinates import CANONICAL_DISTRICT_COORDINATES, normalize_region_name
from app.models.weather_forecast_cache import WeatherForecastCache
from app.services.dhaka_time import DHAKA_TZ, dhaka_today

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
CIVIL_SOURCE = "7timer-civil"
TEMPERATURE_ONLY_CACHE_HOURS = 0.25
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


def _bounded(value, low: float, high: float) -> float | None:
    if type(value) not in (int, float) or not isfinite(value) or not low <= value <= high:
        return None
    return float(value)


def _aggregate_hourly_humidity(hourly_data: Dict[str, Any]) -> Dict[str, float]:
    """Group hours by the provider's requested Asia/Dhaka calendar date."""
    groups: Dict[str, Dict[str, float]] = {}
    for ts, value in zip(hourly_data.get("time") or [], hourly_data.get("relative_humidity_2m") or []):
        humidity = _bounded(value, 0, 100)
        if isinstance(ts, str) and "T" in ts and humidity is not None:
            groups.setdefault(ts.split("T")[0], {})[ts] = humidity
    return {day: sum(hours.values()) / len(hours) for day, hours in groups.items()}


def _forecast_window(rows, today: date, days: int) -> List[Dict[str, Any]]:
    """Exclude past/out-of-range dates even when a forecast was cached before midnight."""
    by_date = {}
    if not isinstance(rows, list):
        return []
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            candidate = date.fromisoformat(row["date"])
        except (KeyError, ValueError, TypeError):
            continue
        if not today <= candidate < today + timedelta(days=days):
            continue
        if not any(row.get(key) is not None for key in (
            "temperature_max", "temperature_min", "temperature_mean",
            "precipitation_mm", "precipitation_probability", "humidity_mean", "wind_speed_max",
        )):
            continue
        by_date[candidate] = {**row, "date": candidate.isoformat()}
    return [by_date[day] for day in sorted(by_date)]


def _open_meteo_forecast(payload, today: date, days: int) -> List[Dict[str, Any]]:
    if not isinstance(payload, dict) or not isinstance(payload.get("daily"), dict):
        return []
    daily = payload["daily"]
    hourly = payload.get("hourly")
    humidity_by_date = _aggregate_hourly_humidity(hourly) if isinstance(hourly, dict) else {}

    def read(key, i, low, high, digits=1):
        values = daily.get(key)
        value = _bounded(values[i], low, high) if isinstance(values, list) and i < len(values) else None
        return round(value, digits) if value is not None else None

    rows = []
    dates = daily.get("time")
    if not isinstance(dates, list):
        return []
    for i, day in enumerate(dates):
        if not isinstance(day, str):
            continue
        maximum = read("temperature_2m_max", i, -80, 65)
        minimum = read("temperature_2m_min", i, -80, 65)
        mean = read("temperature_2m_mean", i, -80, 65)
        if maximum is not None and minimum is not None and minimum > maximum:
            maximum = minimum = mean = None
        humidity = read("relative_humidity_2m_mean", i, 0, 100)
        if humidity is None and day in humidity_by_date:
            humidity = round(humidity_by_date[day], 1)
        probability = read("precipitation_probability_max", i, 0, 100, 0)
        rows.append({
            "date": day,
            "temperature_max": maximum,
            "temperature_min": minimum,
            "temperature_mean": mean,
            "precipitation_mm": read("precipitation_sum", i, 0, 2000),
            "precipitation_probability": int(probability) if probability is not None else None,
            "humidity_mean": humidity,
            "wind_speed_max": read("wind_speed_10m_max", i, 0, 500),
        })
    return _forecast_window(rows, today, days)


def _timestamp(value: datetime) -> str:
    # Database timestamps are stored as naive UTC. Include the offset on the wire.
    return value.replace(tzinfo=timezone.utc).isoformat()


def _response(region, daily, source, fetched, *, stale=False, error=None):
    response = {
        "region": region, "available": bool(daily), "daily": daily,
        "source": source, "fetched_at": _timestamp(fetched), "is_stale": stale,
    }
    if error is not None:
        response["error"] = error
    return response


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



# CIVIL returns three-hour point forecasts, relative humidity, precipitation
# categories and wind-speed bands. Never convert its codes into fake
# precipitation probabilities, daily totals or exact wind speeds.
_CIVIL_WIND_KMH = {
    1: "<1.1", 2: "1.1–12.2", 3: "12.2–28.8", 4: "28.8–38.9",
    5: "38.9–61.9", 6: "61.9–88.2", 7: "88.2–117.4", 8: ">117.4",
}


def _civil_forecast(payload, today: date, days: int) -> List[Dict[str, Any]]:
    if not isinstance(payload, dict) or not isinstance(payload.get("dataseries"), list):
        return []
    try:
        init = datetime.strptime(str(payload["init"]), "%Y%m%d%H").replace(tzinfo=timezone.utc)
    except (KeyError, ValueError, TypeError):
        return []
    groups = {}
    for item in payload["dataseries"]:
        if not isinstance(item, dict):
            continue
        step = item.get("timepoint")
        if type(step) is not int or not 0 <= step <= 192 or step % 3:
            continue
        local = (init + timedelta(hours=step)).astimezone(DHAKA_TZ)
        if today <= local.date() < today + timedelta(days=min(days, 7)):
            groups.setdefault(local.date(), {})[local] = item
    rows = []
    for day, points in sorted(groups.items()):
        samples = list(points.values())
        temps = [v for item in samples if (v := _bounded(item.get("temp2m"), -76, 60)) is not None]
        humidities = []
        winds = []
        precipitation = []
        for item in samples:
            raw = item.get("rh2m")
            if isinstance(raw, str) and raw.endswith("%"):
                try:
                    raw = float(raw[:-1])
                except ValueError:
                    raw = None
            value = _bounded(raw, 0, 100)
            if value is not None:
                humidities.append(value)
            wind = item.get("wind10m")
            code = wind.get("speed") if isinstance(wind, dict) else None
            if type(code) is int and code in _CIVIL_WIND_KMH:
                winds.append(code)
            amt = item.get("prec_amount")
            if type(amt) is int and 0 <= amt <= 9:
                precipitation.append(amt)
        if not temps:
            continue
        outlook = ("indicated" if any(amt > 0 for amt in precipitation) else
                   "none_indicated" if len(precipitation) == len(samples) else None)
        rows.append({
            "date": day.isoformat(),
            "temperature_max": max(temps), "temperature_min": min(temps),
            "temperature_mean": round(sum(temps) / len(temps), 1),
            "precipitation_mm": None, "precipitation_probability": None,
            "humidity_mean": round(sum(humidities) / len(humidities), 1) if humidities else None,
            "wind_speed_max": None,
            "wind_band_kmh": _CIVIL_WIND_KMH[max(winds)] if winds else None,
            "precipitation_outlook": outlook,
            "sample_count": len(samples),
        })
    return _forecast_window(rows, today, min(days, 7))


async def _civil_fallback(region, latitude, longitude, today, days):
    key = f"civil:{region}"
    if monotonic() < _fallback_retry_at.get(key, 0.0):
        return []
    _fallback_retry_at[key] = monotonic() + 300
    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            response = await client.get(FALLBACK_URL, params={
                "lat": round(latitude, 4), "lon": round(longitude, 4),
                "product": "civil", "output": "json",
            })
            if response.status_code in (301, 302, 303, 307, 308):
                redirect = response.next_request
                if (redirect is None or redirect.url.scheme != "https"
                    or redirect.url.netloc != httpx.URL(FALLBACK_URL).netloc
                    or redirect.url.path != "/bin/civil.php"):
                    return []
                response = await client.send(redirect, follow_redirects=False)
            response.raise_for_status()
            payload = response.json()
        return _civil_forecast(payload, today, days)
    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
        logger.warning("Weather CIVIL backup unavailable for %s: %s",
                       region, getattr(getattr(exc, "response", None), "status_code", type(exc).__name__))
        return []


async def _temperature_fallback(region, latitude, longitude, today):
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
            if 0 <= (day - today).days < 7 and -80 <= low <= high <= 65:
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
        return _response(canonical_region, [], "open-meteo", _utcnow(),
                         error=f"Unknown region: {region}")

    lat, lon = coords
    today = dhaka_today(_utcnow())
    forecast_days = max(1, min(days or _get_forecast_days(), 14))
    cache_ttl_hours = _get_cache_ttl_hours()

    cached = None
    cached_daily = []
    age_hours = float("inf")
    if db is not None:
        cached = (
            db.query(WeatherForecastCache)
            .filter(WeatherForecastCache.region == canonical_region)
            .first()
        )
        if cached and (cached.latitude, cached.longitude) == (lat, lon):
            age_hours = (_utcnow() - cached.fetched_at).total_seconds() / 3600
            try:
                cached_daily = _forecast_window(_deserialize_forecast(cached.forecast_data), today, forecast_days)
            except (ValueError, TypeError):
                logger.warning("Ignoring invalid cached forecast for %s", canonical_region)
            is_backup = cached.source in (FALLBACK_SOURCE, CIVIL_SOURCE)
            # Refresh a primary cache after local midnight if the requested
            # horizon became partial; the remaining dates can still serve on error.
            max_age = (TEMPERATURE_ONLY_CACHE_HOURS if cached.source == FALLBACK_SOURCE
                       else FALLBACK_CACHE_HOURS if is_backup else cache_ttl_hours)
            primary_window_current = dhaka_today(cached.fetched_at) == today
            if cached_daily and 0 <= age_hours <= max_age and (
                is_backup or (cached.days >= forecast_days and primary_window_current)
            ):
                return _response(canonical_region, cached_daily, cached.source, cached.fetched_at)

    # Fetch fresh data from Open-Meteo
    base_url = _get_base_url()
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": ",".join(DAILY_VARIABLES),
        "hourly": HOURLY_HUMIDITY_VARIABLE,
        "forecast_days": forecast_days,
        "timezone": "Asia/Dhaka",
        "temperature_unit": "celsius",
        "precipitation_unit": "mm",
        "wind_speed_unit": "kmh",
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
            logger.warning("Open-Meteo timeout for %s (attempt %s)", canonical_region, attempt + 1)
        except httpx.HTTPStatusError as e:
            status = e.response.status_code
            last_error = f"HTTP {status}"
            logger.warning("Open-Meteo HTTP %s for %s", status, canonical_region)
            if status == 429:
                _open_meteo_retry_at = monotonic() + _backoff_seconds(e.response)
                rate_limited = True
                break
        except (httpx.HTTPError, ValueError) as e:
            # Exception text can include a commercial API key in the URL.
            last_error = "Provider response could not be read"
            logger.warning("Open-Meteo error for %s (attempt %s): %s",
                           canonical_region, attempt + 1, type(e).__name__)
    daily_forecast = _open_meteo_forecast(data, today, forecast_days)
    if daily_forecast:
        fetched = _utcnow()
        _save_forecast(db, cached, canonical_region, lat, lon, daily_forecast,
                       "open-meteo", forecast_days, fetched)
        return _response(canonical_region, daily_forecast, "open-meteo", fetched)

    # Keep the richer, still-usable primary forecast instead of overwriting
    # it with temperature-only fallback data during a brief provider outage.
    cache_usable = cached_daily and 0 <= age_hours <= MAX_STALE_HOURS
    if cache_usable and cached.source not in (FALLBACK_SOURCE, CIVIL_SOURCE):
        return _response(canonical_region, cached_daily, cached.source, cached.fetched_at, stale=True)

    civil = await _civil_fallback(canonical_region, lat, lon, today, forecast_days)
    if civil:
        fetched = _utcnow()
        _save_forecast(db, cached, canonical_region, lat, lon, civil,
                       CIVIL_SOURCE, len(civil), fetched)
        return _response(canonical_region, civil, CIVIL_SOURCE, fetched)
    # Preserve the richer cached CIVIL forecast if its refresh failed.
    if cache_usable and cached.source == CIVIL_SOURCE:
        return _response(canonical_region, cached_daily, cached.source, cached.fetched_at, stale=True)

    fallback = await _temperature_fallback(canonical_region, lat, lon, today)
    if fallback:
        fetched = _utcnow()
        _save_forecast(db, cached, canonical_region, lat, lon, fallback,
                       FALLBACK_SOURCE, len(fallback), fetched)
        return _response(canonical_region, fallback[:forecast_days], FALLBACK_SOURCE, fetched)
    if cache_usable:
        return _response(canonical_region, cached_daily, cached.source, cached.fetched_at, stale=True)

    return _response(canonical_region, [], "open-meteo", _utcnow(),
                     error=f"Weather forecast unavailable: {last_error or 'No current dates from provider'}")
