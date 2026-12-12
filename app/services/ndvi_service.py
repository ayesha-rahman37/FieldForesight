from datetime import datetime, timezone

from sqlalchemy.orm import Session
from app.data.district_coordinates import normalize_region_name
from app.models.ndvi_cache import NDVICache
from app.schemas.ndvi import NDVIResponse
from app.services.risk_service import _ndvi_max_age_days


def get_ndvi_for_region(region_name: str, db: Session) -> NDVIResponse:
    canonical = normalize_region_name(region_name)
    record = (
        db.query(NDVICache)
        .filter(
            (NDVICache.region_name.ilike(canonical))
            | (NDVICache.region_name.ilike(region_name.strip()))
        )
        .order_by(NDVICache.computed_at.desc())
        .first()
    )
    if not record or record.ndvi_value is None:
        return NDVIResponse(
            region=region_name,
            vegetation_status="Unavailable (not yet computed)",
            ndvi_value=None,
            computed_at=None,
            fresh=False,
            source="ndvi_cache",
        )

    fresh = False
    if record.computed_at is not None:
        age_days = (datetime.now(timezone.utc).replace(tzinfo=None) - record.computed_at).days
        fresh = age_days <= _ndvi_max_age_days()

    return NDVIResponse(
        region=region_name,
        vegetation_status=record.vegetation_status,
        ndvi_value=record.ndvi_value,
        computed_at=record.computed_at,
        fresh=fresh,
        source="ndvi_cache",
    )
