from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Float, Integer, String, Text
from app.database import Base


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class WeatherForecastCache(Base):
    __tablename__ = "weather_forecast_cache"

    id = Column(Integer, primary_key=True, index=True)
    region = Column(String(100), nullable=False, index=True)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    forecast_data = Column(Text, nullable=False)
    fetched_at = Column(DateTime, default=_utcnow, nullable=False)
    source = Column(String(50), default="open-meteo", nullable=False)
    is_stale = Column(Integer, default=0, nullable=False)
    days = Column(Integer, default=14, nullable=False)