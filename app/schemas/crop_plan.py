from datetime import date
from typing import Optional, List
from pydantic import BaseModel, ConfigDict, field_validator


class CropPlanBase(BaseModel):
    crop: str
    district: str
    variety_code: str
    season: str
    sowing_date: date
    is_active: bool = True


class CropPlanCreate(CropPlanBase):
    # Season is auto-detected from crop + sowing_date in the create route
    # when omitted (the frontend does not send it).
    season: Optional[str] = None

    @field_validator("sowing_date")
    @classmethod
    def validate_sowing_date(cls, v: date) -> date:
        from datetime import timedelta

        from app.services.dhaka_time import dhaka_today

        today = dhaka_today()
        max_future = today + timedelta(days=30)
        if v > max_future:
            raise ValueError(
                "Sowing date cannot be more than 30 days in the future. "
                "বপনের তারিখ আজ থেকে ৩০ দিনের বেশি ভবিষ্যতে হতে পারে না।"
            )
        # The lower bound (maturity + 30 days) will be checked in the endpoint
        # since it depends on the variety's maturity_days
        return v


class CropPlanUpdate(BaseModel):
    crop: Optional[str] = None
    district: Optional[str] = None
    variety_code: Optional[str] = None
    season: Optional[str] = None
    sowing_date: Optional[date] = None
    harvested_at: Optional[date] = None
    is_active: Optional[bool] = None


class CropPlanResponse(CropPlanBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    expected_harvest_date: Optional[date] = None
    harvested_at: Optional[date] = None
    created_at: date
    updated_at: date

    # Computed fields (not stored in DB)
    days_since_sowing: Optional[int] = None
    days_to_harvest: Optional[int] = None
    progress_pct: Optional[float] = None


class CropPlanListResponse(BaseModel):
    plans: List[CropPlanResponse]
    total: int
