from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from typing import List, Optional

from app.data.district_coordinates import normalize_region_name
from app.database import get_db
from app.services.weather_forecast_service import fetch_weather_forecast

router = APIRouter()


class WeatherDailyForecast(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: str
    temperature_max: Optional[float] = None
    temperature_min: Optional[float] = None
    temperature_mean: Optional[float] = None
    precipitation_mm: Optional[float] = None
    precipitation_probability: Optional[int] = None
    humidity_mean: Optional[float] = None
    wind_speed_max: Optional[float] = None
    wind_band_kmh: Optional[str] = None
    precipitation_outlook: Optional[str] = None
    sample_count: Optional[int] = None


class WeatherForecastResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    region: str
    available: bool
    daily: List[WeatherDailyForecast] = []
    fetched_at: str
    source: str
    is_stale: bool
    error: Optional[str] = None


@router.get("/weather/forecast", response_model=WeatherForecastResponse)
async def get_weather_forecast(
    region: str = Query(..., description="District name (e.g., Rangpur, Dhaka)"),
    days: int = Query(7, ge=1, le=14, description="Number of forecast days (1-14)"),
    db: Session = Depends(get_db),
):
    """
    Get weather forecast for a district.
    
    Returns 7-14 day forecast with:
    - Daily max/min/mean temperature
    - Precipitation sum and probability
    - Humidity (mean)
    - Wind speed max
    
    Cached for 1-3 hours (configurable). Returns stale cache up to 6 hours old if API fails.
    """
    canonical_region = normalize_region_name(region)
    return await fetch_weather_forecast(canonical_region, days, db)