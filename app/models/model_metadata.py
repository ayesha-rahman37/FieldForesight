from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    String,
    UniqueConstraint,
)
from app.database import Base


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ModelMetadata(Base):
    __tablename__ = "model_metadata"
    __table_args__ = (
        UniqueConstraint(
            "crop",
            "region",
            "season",
            "dataset_version",
            name="uq_model_metadata_crop_region_season_dataset",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    model_name = Column(String(100), nullable=False)
    model_version = Column(String(100), nullable=False)
    crop = Column(String(100), nullable=False)
    region = Column(String(100), nullable=False)
    season = Column(String(20), nullable=False)
    dataset_version = Column(String(20), nullable=False, default="v2")
    # Explicitly labels models that pool observations across groups. The
    # seasonal pipeline never creates pooled models; the flag exists so any
    # future fallback cannot masquerade as a per-group seasonal model.
    is_pooled = Column(Boolean, nullable=False, default=False)
    model_path = Column(String(255), nullable=False)
    training_records = Column(Integer, nullable=False)
    mae = Column(Float, nullable=True)
    rmse = Column(Float, nullable=True)
    mape = Column(Float, nullable=True)
    recent_weighting_enabled = Column(Boolean, default=True, nullable=False)
    trained_at = Column(DateTime, default=_utcnow, nullable=False)
