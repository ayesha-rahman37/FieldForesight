from datetime import date, datetime, timezone, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.farm_plan import FarmPlan
from app.models.user import User
from app.services.auth_service import get_current_user

router = APIRouter()
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class FarmPlanInputs(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    crop: Label
    district: Label
    season: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
    source: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
    quote_date: date
    hectares: float = Field(gt=0, le=100000)
    yield_t_ha: float = Field(ge=0, le=1000)
    price_bdt_kg: float = Field(gt=0, le=100000)
    production_bdt: float = Field(ge=0, le=1e12)
    selling_bdt: float = Field(ge=0, le=1e12)

    @field_validator("quote_date")
    @classmethod
    def quote_not_in_future(cls, value):
        today = datetime.now(timezone(timedelta(hours=6))).date()
        if value > today:
            raise ValueError("Quote date cannot be in the future")
        return value


class FarmPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    inputs: FarmPlanInputs
    created_at: datetime


@router.post("/farm-plans", response_model=FarmPlanResponse, status_code=201)
def save_plan(payload: FarmPlanInputs, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    plan = FarmPlan(user_id=user.id, inputs=payload.model_dump(mode="json"))
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return plan


@router.get("/farm-plans", response_model=list[FarmPlanResponse])
def list_plans(offset: int = Query(0, ge=0), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return (db.query(FarmPlan).filter(FarmPlan.user_id == user.id)
            .order_by(FarmPlan.id.desc()).offset(offset).limit(50).all())


@router.get("/farm-plans/{plan_id}", response_model=FarmPlanResponse)
def get_plan(plan_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    plan = db.query(FarmPlan).filter(FarmPlan.id == plan_id, FarmPlan.user_id == user.id).first()
    if plan is None:
        raise HTTPException(404, "Farm plan not found")
    return plan
