from sqlalchemy import (
    Column,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.database import Base


class HistoricalYield(Base):
    __tablename__ = "historical_yields"
    __table_args__ = (
        UniqueConstraint(
            "crop_id",
            "region_id",
            "season",
            "year",
            name="uq_historical_yield_crop_region_season_year",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    crop_id = Column(Integer, ForeignKey("crops.id"), nullable=False)
    region_id = Column(Integer, ForeignKey("regions.id"), nullable=False)
    season = Column(String(20), nullable=False)
    year = Column(Integer, nullable=False)
    rainfall = Column(Float, nullable=True)     # mm
    yield_value = Column(Float, nullable=False) # ton/hectare

    # Traceability back to the published source and QA decision. These are
    # populated from the v2 seasonal dataset; QA-flagged rows are never
    # loaded into the model but the field remains part of the record shape.
    source_name = Column(String(255), nullable=True)
    source_url = Column(String(512), nullable=True)
    qa_flag = Column(String(512), nullable=True)

    crop = relationship("Crop")
    region = relationship("Region")
