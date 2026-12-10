from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Float, Integer, String, ForeignKey
from app.database import Base


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class PredictionHistory(Base):
    __tablename__ = "prediction_history"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)

    crop = Column(String(100), nullable=False)
    region = Column(String(100), nullable=False)
    season = Column(String(20), nullable=True)
    variety = Column(String(50), nullable=False)
    cropping_type = Column(String(50), nullable=False)

    predicted_yield = Column(Float, nullable=False)
    lower_bound = Column(Float, nullable=False)
    upper_bound = Column(Float, nullable=False)

    created_at = Column(DateTime, default=_utcnow, nullable=False)
