"""Compatibility entry point for the retired legacy yield forecast."""

from sqlalchemy.orm import Session


LEGACY_FORECAST_UNAVAILABLE = (
    "This legacy forecast has been retired. Open Yield Insights > Seasonal Yield "
    "and select a crop, district, and season for an estimate from the current dataset."
)


def get_prediction(
    crop: str,
    region: str,
    variety: str = "HYV",
    cropping_type: str = "single",
    db: Session | None = None,
    rainfall_adjustment_percent: float = 0.0,
    temperature_adjustment_percent: float = 0.0,
):
    """Reject the old request shape rather than guessing a season or using old data."""
    raise ValueError(LEGACY_FORECAST_UNAVAILABLE)
