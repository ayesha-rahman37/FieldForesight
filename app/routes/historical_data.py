from fastapi import APIRouter, Depends, HTTPException

from app.data.district_coordinates import normalize_region_name
from app.routes.seasonal_yield import ARTIFACT, _load
from app.services.auth_service import get_current_user

router = APIRouter(dependencies=[Depends(get_current_user)])


@router.get("/historical-data")
def get_historical_data(crop: str, region: str):
    """Area-weighted yield for the observed seasons in the current dataset."""
    try:
        history = _load(ARTIFACT.stat().st_mtime_ns)["observed_history"]
    except (OSError, ValueError, KeyError) as exc:
        raise HTTPException(503, "Historical observations are not available for this release.") from exc
    district = normalize_region_name(region).casefold()
    rows = [r for r in history if r["crop"].casefold() == crop.strip().casefold()
            and normalize_region_name(r["district"]).casefold() == district]
    if not rows:
        raise HTTPException(404, "No observations in the current dataset for this crop and district.")
    rows.sort(key=lambda r: r["year"])
    return {
        "years": [r["year"] for r in rows],
        "yield": [r["yield_t_ha"] for r in rows],
        "rainfall": [],
        "season_counts": [r["seasons"] for r in rows],
        "source_type": "current_dataset_area_weighted",
    }
