import json
import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch
from sqlalchemy.orm import Session

from app.services import weather_forecast_service as svc
from app.services.weather_forecast_service import fetch_weather_forecast

# A fixed UTC timestamp makes the calendar tests independent of the run date.
_NOW = datetime(2026, 12, 10, 4, 0)


@pytest.fixture(autouse=True)
def isolate_clock_and_backoff(monkeypatch):
    monkeypatch.setattr(svc, "_utcnow", lambda: _NOW)
    monkeypatch.setattr(svc, "_open_meteo_retry_at", 0.0)
    monkeypatch.setattr(svc, "_fallback_retry_at", {})
    monkeypatch.delenv("OPEN_METEO_API_KEY", raising=False)


def _rangpur_cache(*, hours=1, source="open-meteo", rows=None):
    entry = MagicMock(spec=WeatherForecastCache)
    entry.latitude, entry.longitude = svc.CANONICAL_DISTRICT_COORDINATES["Rangpur"]
    entry.forecast_data = json.dumps(_CACHED_DATA if rows is None else rows)
    entry.fetched_at = _NOW - timedelta(hours=hours)
    entry.source = source
    entry.days = 7
    return entry
from app.models.weather_forecast_cache import WeatherForecastCache


_CACHED_DATA = [{
    "date": "2026-12-10", "temperature_max": 28.5, "temperature_min": 18.0,
    "temperature_mean": 23.2, "precipitation_mm": 0.0,
    "precipitation_probability": 10, "humidity_mean": 65.0, "wind_speed_max": 12.5,
}]


class MockResponse:
    def __init__(self, json_data, status_code=200):
        self._json_data = json_data
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx
            raise httpx.HTTPStatusError(
                "Error", request=MagicMock(), response=self
            )

    def json(self):
        return self._json_data


@pytest.fixture
def mock_db():
    return MagicMock(spec=Session)


@pytest.fixture
def sample_open_meteo_response():
    return {
        "daily": {
            "time": ["2026-12-10", "2026-12-11", "2026-12-12"],
            "temperature_2m_max": [28.5, 29.0, 27.5],
            "temperature_2m_min": [18.0, 18.5, 17.0],
            "temperature_2m_mean": [23.2, 23.7, 22.2],
            "precipitation_sum": [0.0, 2.5, 0.0],
            "precipitation_probability_max": [10, 60, 5],
            "relative_humidity_2m_mean": [65, 75, 60],
            "wind_speed_10m_max": [12.5, 15.0, 10.0],
        },
        "hourly": {
            "time": [
                "2026-12-10T00:00",
                "2026-12-10T01:00",
                "2026-12-11T00:00",
                "2026-12-11T01:00",
            ],
            "relative_humidity_2m": [70, 72, 80, 78],
        },
    }


@pytest.mark.asyncio
async def test_fetch_weather_forecast_success(mock_db, sample_open_meteo_response):
    """Test successful weather forecast fetch from Open-Meteo."""
    mock_db.query.return_value.filter.return_value.first.return_value = None

    with patch("app.services.weather_forecast_service.httpx.AsyncClient") as mock_client:
        mock_client.return_value.__aenter__.return_value.get = AsyncMock(
            return_value=MockResponse(sample_open_meteo_response)
        )

        result = await fetch_weather_forecast("Rangpur", days=7, db=mock_db)

    assert result["available"] is True
    assert result["region"] == "Rangpur"
    assert result["source"] == "open-meteo"
    assert result["is_stale"] is False
    assert len(result["daily"]) == 3
    assert result["daily"][0]["temperature_max"] == 28.5
    assert result["daily"][0]["precipitation_probability"] == 10
    assert result["daily"][0]["humidity_mean"] == 65.0
    assert result["fetched_at"] == "2026-12-10T04:00:00+00:00"
    params = mock_client.return_value.__aenter__.return_value.get.await_args.kwargs["params"]
    assert params["timezone"] == "Asia/Dhaka"
    assert params["wind_speed_unit"] == "kmh"
    assert params["precipitation_unit"] == "mm"
    assert (params["latitude"], params["longitude"]) == svc.CANONICAL_DISTRICT_COORDINATES["Rangpur"]

    # Verify cache was saved
    mock_db.add.assert_called_once()
    mock_db.commit.assert_called_once()


@pytest.mark.asyncio
async def test_fetch_weather_forecast_cache_hit(mock_db, sample_open_meteo_response):
    """Test cache hit - no second HTTP call when cache is fresh."""
    cached_data = [
        {
            "date": "2026-12-10",
            "temperature_max": 28.5,
            "temperature_min": 18.0,
            "temperature_mean": 23.2,
            "precipitation_mm": 0.0,
            "precipitation_probability": 10,
            "humidity_mean": 65.0,
            "wind_speed_max": 12.5,
        }
    ]

    cached_entry = _rangpur_cache()
    cached_entry.forecast_data = json.dumps(_CACHED_DATA)
    cached_entry.fetched_at = _NOW - timedelta(hours=1)
    cached_entry.source = "open-meteo"
    cached_entry.is_stale = 0
    cached_entry.days = 7

    mock_db.query.return_value.filter.return_value.first.return_value = cached_entry

    with patch("app.services.weather_forecast_service.httpx.AsyncClient") as mock_client:
        result = await fetch_weather_forecast("Rangpur", days=7, db=mock_db)

        # HTTP client should NOT be called
        mock_client.assert_not_called()

    assert result["available"] is True
    assert result["is_stale"] is False
    assert len(result["daily"]) == 1


@pytest.mark.asyncio
async def test_fetch_weather_forecast_stale_cache_returned(mock_db, sample_open_meteo_response):
    """Test stale cache (older than TTL but within 6h) is returned and marked stale."""
    cached_entry = _rangpur_cache()
    cached_entry.forecast_data = json.dumps(_CACHED_DATA)
    cached_entry.fetched_at = _NOW - timedelta(hours=4)
    cached_entry.source = "open-meteo"
    cached_entry.is_stale = 0
    cached_entry.days = 7

    mock_db.query.return_value.filter.return_value.first.return_value = cached_entry

    with patch("app.services.weather_forecast_service.httpx.AsyncClient") as mock_client:
        # Simulate API failure
        import httpx
        mock_client.return_value.__aenter__.return_value.get = AsyncMock(
            side_effect=httpx.TimeoutException("Timeout")
        )

        result = await fetch_weather_forecast("Rangpur", days=7, db=mock_db)

    assert result["available"] is True
    assert result["is_stale"] is True
    assert "stale" in str(result["fetched_at"]).lower() or result["is_stale"] is True


@pytest.mark.asyncio
async def test_fetch_weather_forecast_timeout_returns_unavailable(mock_db):
    """Test timeout returns unavailable with clear error, no fake data."""
    mock_db.query.return_value.filter.return_value.first.return_value = None

    with patch("app.services.weather_forecast_service.httpx.AsyncClient") as mock_client:
        import httpx
        mock_client.return_value.__aenter__.return_value.get = AsyncMock(
            side_effect=httpx.TimeoutException("Timeout after 5s")
        )

        result = await fetch_weather_forecast("Rangpur", days=7, db=mock_db)

    assert result["available"] is False
    assert result["error"] is not None
    assert "unavailable" in result["error"].lower() or "timeout" in result["error"].lower()
    assert result["daily"] == []


@pytest.mark.asyncio
async def test_fetch_weather_forecast_invalid_region(mock_db):
    """Test invalid region returns unavailable with clear error."""
    result = await fetch_weather_forecast("InvalidDistrictXYZ", days=7, db=mock_db)

    assert result["available"] is False
    assert result["error"] is not None
    assert "unknown region" in result["error"].lower()
    assert result["daily"] == []


@pytest.mark.asyncio
async def test_fetch_weather_forecast_retry_on_failure(mock_db, sample_open_meteo_response):
    """Test one retry on failure before giving up."""
    mock_db.query.return_value.filter.return_value.first.return_value = None

    with patch("app.services.weather_forecast_service.httpx.AsyncClient") as mock_client:
        import httpx
        # First call fails, second succeeds
        mock_client.return_value.__aenter__.return_value.get = AsyncMock(
            side_effect=[
                httpx.TimeoutException("Timeout"),
                MockResponse(sample_open_meteo_response),
            ]
        )

        result = await fetch_weather_forecast("Rangpur", days=7, db=mock_db)

    assert result["available"] is True
    assert mock_client.return_value.__aenter__.return_value.get.call_count == 2


@pytest.mark.asyncio
async def test_fetch_weather_forecast_humidity_aggregation_from_hourly(mock_db):
    """Test humidity is aggregated from hourly when daily not available."""
    response_no_daily_humidity = {
        "daily": {
            "time": ["2026-12-10", "2026-12-11"],
            "temperature_2m_max": [28.5, 29.0],
            "temperature_2m_min": [18.0, 18.5],
            "temperature_2m_mean": [23.2, 23.7],
            "precipitation_sum": [0.0, 2.5],
            "precipitation_probability_max": [10, 60],
            "relative_humidity_2m_mean": [None, None],  # Not available
            "wind_speed_10m_max": [12.5, 15.0],
        },
        "hourly": {
            "time": [
                "2026-12-10T00:00", "2026-12-10T06:00", "2026-12-10T12:00", "2026-12-10T18:00",
                "2026-12-11T00:00", "2026-12-11T06:00", "2026-12-11T12:00", "2026-12-11T18:00",
            ],
            "relative_humidity_2m": [70, 65, 60, 68, 75, 72, 68, 74],
        },
    }

    mock_db.query.return_value.filter.return_value.first.return_value = None

    with patch("app.services.weather_forecast_service.httpx.AsyncClient") as mock_client:
        mock_client.return_value.__aenter__.return_value.get = AsyncMock(
            return_value=MockResponse(response_no_daily_humidity)
        )

        result = await fetch_weather_forecast("Rangpur", days=7, db=mock_db)

    assert result["available"] is True
    # Humidity should be averaged from hourly: day 1 = (70+65+60+68)/4 = 65.75 -> 65.8
    assert result["daily"][0]["humidity_mean"] == 65.8
    assert result["daily"][1]["humidity_mean"] == 72.2


@pytest.mark.asyncio
async def test_fetch_weather_forecast_all_retries_fail_then_stale_cache(mock_db, sample_open_meteo_response):
    """Test when all retries fail, stale cache (within 6h) is returned."""
    cached_entry = _rangpur_cache()
    cached_entry.forecast_data = json.dumps(_CACHED_DATA)
    cached_entry.fetched_at = _NOW - timedelta(hours=3)
    cached_entry.source = "open-meteo"
    cached_entry.is_stale = 0
    cached_entry.days = 7

    mock_db.query.return_value.filter.return_value.first.return_value = cached_entry

    with patch("app.services.weather_forecast_service.httpx.AsyncClient") as mock_client:
        import httpx
        mock_client.return_value.__aenter__.return_value.get = AsyncMock(
            side_effect=httpx.TimeoutException("Timeout")
        )

        result = await fetch_weather_forecast("Rangpur", days=7, db=mock_db)

    assert result["available"] is True
    assert result["is_stale"] is True


@pytest.mark.asyncio
async def test_fetch_weather_forecast_all_retries_fail_no_cache(mock_db):
    """Test when all retries fail and no cache, returns unavailable."""
    mock_db.query.return_value.filter.return_value.first.return_value = None

    with patch("app.services.weather_forecast_service.httpx.AsyncClient") as mock_client:
        import httpx
        mock_client.return_value.__aenter__.return_value.get = AsyncMock(
            side_effect=httpx.TimeoutException("Timeout")
        )

        result = await fetch_weather_forecast("Rangpur", days=7, db=mock_db)

    assert result["available"] is False
    assert result["error"] is not None
    assert result["daily"] == []

@pytest.mark.asyncio
async def test_429_uses_truthful_temperature_backup(mock_db, monkeypatch):
    from app.services import weather_forecast_service as svc
    monkeypatch.setattr(svc, "_civil_fallback", AsyncMock(return_value=[]))
    from app.services.dhaka_time import dhaka_today
    monkeypatch.setattr(svc, "_open_meteo_retry_at", 0.0)
    monkeypatch.setattr(svc, "_fallback_retry_at", {})
    today = dhaka_today(_NOW)
    mock_db.query.return_value.filter.return_value.first.return_value = None
    payload = {"dataseries": [
        {"date": int(today.strftime("%Y%m%d")), "temp2m": {"max": 25, "min": 17}},
        {"date": int((today + timedelta(days=1)).strftime("%Y%m%d")),
         "temp2m": {"max": 20, "min": -9999}},
    ]}
    with patch.object(svc.httpx, "AsyncClient") as client:
        call = AsyncMock(side_effect=[MockResponse({}, 429), MockResponse(payload)])
        client.return_value.__aenter__.return_value.get = call
        result = await svc.fetch_weather_forecast("Rangpur", days=7, db=mock_db)
    assert call.await_count == 2
    assert call.await_args_list[0].args[0] == svc.OPEN_METEO_BASE_URL
    assert call.await_args_list[1].args[0] == svc.FALLBACK_URL
    assert result["available"] and result["source"] == "7timer"
    assert len(result["daily"]) == 1
    day = result["daily"][0]
    assert day["date"] == today.isoformat() and day["temperature_max"] == 25
    assert all(day[key] is None for key in ("precipitation_mm", "precipitation_probability", "humidity_mean", "wind_speed_max"))
    assert mock_db.add.call_args.args[0].source == "7timer"


@pytest.mark.asyncio
async def test_backup_cache_reused_for_another_horizon(mock_db):
    from app.services import weather_forecast_service as svc
    cached = _rangpur_cache()
    cached.source = "7timer"
    cached.fetched_at = svc._utcnow() - timedelta(minutes=10)
    cached.days = 6
    cached.forecast_data = json.dumps(_CACHED_DATA)
    mock_db.query.return_value.filter.return_value.first.return_value = cached
    with patch.object(svc.httpx, "AsyncClient") as client:
        result = await svc.fetch_weather_forecast("Rangpur", days=7, db=mock_db)
    client.assert_not_called()
    assert result["available"] and result["source"] == "7timer"


@pytest.mark.asyncio
@pytest.mark.parametrize("safe", [True, False])
async def test_7timer_civillight_redirect(mock_db, monkeypatch, safe):
    import httpx
    from app.services import weather_forecast_service as svc
    monkeypatch.setattr(svc, "_civil_fallback", AsyncMock(return_value=[]))
    from app.services.dhaka_time import dhaka_today

    monkeypatch.setattr(svc, "_open_meteo_retry_at", 0.0)
    monkeypatch.setattr(svc, "_fallback_retry_at", {})
    mock_db.query.return_value.filter.return_value.first.return_value = None
    requested = []

    def upstream(request):
        requested.append(request.url)
        if request.url.host == "api.open-meteo.com":
            return httpx.Response(429)
        if request.url.path == "/bin/api.pl":
            target = ("/bin/civillight.php?output=json" if safe
                      else "https://example.invalid/bin/civillight.php")
            return httpx.Response(302, headers={"Location": target})
        assert request.url.host == "www.7timer.info"
        return httpx.Response(200, json={"dataseries": [{
            "date": int(dhaka_today(_NOW).strftime("%Y%m%d")),
            "temp2m": {"max": 24, "min": 18},
        }]})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(svc.httpx, "AsyncClient", lambda **kw: real_client(
        transport=httpx.MockTransport(upstream), **kw))
    monkeypatch.delenv("OPEN_METEO_API_KEY", raising=False)
    result = await svc.fetch_weather_forecast("Rangpur", days=7, db=mock_db)
    assert result["available"] is safe
    assert [url.path for url in requested] == (
        ["/v1/forecast", "/bin/api.pl", "/bin/civillight.php"] if safe else
        ["/v1/forecast", "/bin/api.pl"])
    if safe:
        assert result["source"] == "7timer"
        assert result["daily"][0]["temperature_min"] == 18
        assert result["daily"][0]["precipitation_mm"] is None


def test_hourly_fallback_tracks_calendar_date_and_preserves_zero():
    result = svc._open_meteo_forecast({
        "daily": {
            "time": ["2026-12-09", "2026-12-10", "2026-12-11", "2026-12-12"],
            "temperature_2m_max": [25, 25, 27, 29],
            "relative_humidity_2m_mean": [80, None, None, None],
            "precipitation_sum": [0, 0, None, -9999],
        },
        "hourly": {
            "time": ["2026-12-12T06:00", "2026-12-12T18:00", "2026-12-10T06:00"],
            "relative_humidity_2m": [90, None, 70],
        },
    }, _NOW.date(), 3)
    assert [day["date"] for day in result] == ["2026-12-10", "2026-12-11", "2026-12-12"]
    assert [day["humidity_mean"] for day in result] == [70.0, None, 90.0]
    assert [day["precipitation_mm"] for day in result] == [0.0, None, None]


@pytest.mark.asyncio
async def test_cache_crossing_dhaka_midnight_refreshes_and_never_reuses_yesterday(mock_db, monkeypatch):
    now = datetime(2026, 12, 10, 18, 20)  # Dec 11 in Dhaka, Dec 10 UTC
    monkeypatch.setattr(svc, "_utcnow", lambda: now)
    cached = _rangpur_cache(rows=[*_CACHED_DATA, {**_CACHED_DATA[0], "date": "2026-12-11"}])
    cached.fetched_at = now - timedelta(hours=1)
    mock_db.query.return_value.filter.return_value.first.return_value = cached
    with patch.object(svc.httpx, "AsyncClient") as client:
        call = AsyncMock(return_value=MockResponse({}, 429))
        client.return_value.__aenter__.return_value.get = call
        result = await fetch_weather_forecast("Rangpur", days=7, db=mock_db)
    assert result["source"] == "open-meteo"
    assert result["is_stale"] is True
    assert [day["date"] for day in result["daily"]] == ["2026-12-11"]
    call.assert_awaited_once()  # keep usable primary cache, don't overwrite with 7Timer


@pytest.mark.asyncio
async def test_mismatched_district_coordinates_do_not_reuse_cache(mock_db, sample_open_meteo_response):
    cached = _rangpur_cache()
    cached.latitude, cached.longitude = svc.CANONICAL_DISTRICT_COORDINATES["Dhaka"]
    mock_db.query.return_value.filter.return_value.first.return_value = cached
    with patch.object(svc.httpx, "AsyncClient") as client:
        call = AsyncMock(return_value=MockResponse(sample_open_meteo_response))
        client.return_value.__aenter__.return_value.get = call
        result = await fetch_weather_forecast("Rangpur", days=7, db=mock_db)
    call.assert_awaited_once()
    assert result["available"] and len(result["daily"]) == 3


def test_weather_endpoint_exposes_partial_forecast_without_inventing_metrics(mock_db, monkeypatch):
    monkeypatch.setattr(svc, "_civil_fallback", AsyncMock(return_value=[]))
    import httpx
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.routes.weather import router, get_db

    requested = []
    def upstream(req):
        requested.append(req.url)
        if req.url.host == "api.open-meteo.com":
            return httpx.Response(503)
        return httpx.Response(200, json={"dataseries": [
            {"date": 20261209, "temp2m": {"max": 25, "min": 17}},
            {"date": 20261211, "temp2m": {"max": 24, "min": 18}},
            {"date": 20261217, "temp2m": {"max": 26, "min": 20}},
        ]})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(svc.httpx, "AsyncClient", lambda **kwargs: real_client(
        transport=httpx.MockTransport(upstream), **kwargs))
    mock_db.query.return_value.filter.return_value.first.return_value = None
    app = FastAPI()
    app.include_router(router, prefix="/api")
    app.dependency_overrides[get_db] = lambda: mock_db
    result = TestClient(app).get("/api/weather/forecast", params={"region": "Rangpur", "days": 7})
    assert result.status_code == 200
    forecast = result.json()
    assert forecast["region"] == "Rangpur" and forecast["source"] == "7timer"
    assert forecast["available"] and not forecast["is_stale"]
    assert forecast["fetched_at"].endswith("+00:00")
    assert [day["date"] for day in forecast["daily"]] == ["2026-12-11"]
    assert forecast["daily"][0]["temperature_max"] == 24
    assert forecast["daily"][0]["precipitation_mm"] is None
    assert len(requested) == 3

def _civil_payload():
    return {"init": "2026120918", "dataseries": [
        {"timepoint": 0, "temp2m": 19, "rh2m": "75%", "wind10m": {"speed": 2}, "prec_amount": 0},
        {"timepoint": 3, "temp2m": 24, "rh2m": "50%", "wind10m": {"speed": 3}, "prec_amount": 2},
        {"timepoint": 24, "temp2m": 18, "rh2m": "90%", "wind10m": {"speed": 1}, "prec_amount": 0},
        {"timepoint": 27, "temp2m": 21, "rh2m": "-9999%", "wind10m": {"speed": -9999}, "prec_amount": -9999},
    ]}


def test_civil_forecast_uses_dhaka_dates_and_truthful_categories():
    rows = svc._civil_forecast(_civil_payload(), _NOW.date(), 7)
    assert [row["date"] for row in rows] == ["2026-12-10", "2026-12-11"]
    a, b = rows
    assert (a["temperature_min"], a["temperature_max"], a["humidity_mean"]) == (19, 24, 62.5)
    assert a["wind_band_kmh"] == "12.2–28.8" and a["precipitation_outlook"] == "indicated"
    assert a["sample_count"] == 2
    assert a["wind_speed_max"] is None and a["precipitation_mm"] is None and a["precipitation_probability"] is None
    assert b["humidity_mean"] == 90 and b["precipitation_outlook"] is None
    assert b["wind_band_kmh"] == "<1.1"


@pytest.mark.asyncio
async def test_429_uses_rich_civil_fallback(mock_db):
    mock_db.query.return_value.filter.return_value.first.return_value = None
    with patch.object(svc.httpx, "AsyncClient") as client:
        call = AsyncMock(side_effect=[MockResponse({}, 429), MockResponse(_civil_payload())])
        client.return_value.__aenter__.return_value.get = call
        result = await svc.fetch_weather_forecast("Rangpur", days=7, db=mock_db)
    assert call.await_count == 2
    assert call.await_args_list[1].kwargs["params"]["product"] == "civil"
    assert result["source"] == "7timer-civil" and result["available"]
    assert result["daily"][0]["humidity_mean"] == 62.5
    assert mock_db.add.call_args.args[0].source == "7timer-civil"


@pytest.mark.asyncio
async def test_rich_civil_cache_reused(mock_db):
    cached = _rangpur_cache(hours=2, source="7timer-civil", rows=svc._civil_forecast(_civil_payload(), _NOW.date(), 7))
    mock_db.query.return_value.filter.return_value.first.return_value = cached
    with patch.object(svc.httpx, "AsyncClient") as client:
        result = await svc.fetch_weather_forecast("Rangpur", days=7, db=mock_db)
    client.assert_not_called()
    assert result["source"] == "7timer-civil"
