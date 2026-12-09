"""Optional profile information scoped to the authenticated account."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.account_profile import AccountProfile
from app.models.user import User
from app.services.auth_service import get_current_user

router = APIRouter(prefix='/api/auth', tags=['Account'])


class ProfileInput(BaseModel):
    model_config = ConfigDict(extra='forbid', from_attributes=True)
    display_name: str | None = Field(None, max_length=80)
    district: str | None = Field(None, max_length=80)
    bio: str | None = Field(None, max_length=400)


@router.get('/profile', response_model=ProfileInput)
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.get(AccountProfile, user.id) or ProfileInput()


@router.put('/profile', response_model=ProfileInput)
def save_profile(payload: ProfileInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(AccountProfile, user.id)
    if row is None:
        row = AccountProfile(user_id=user.id)
        db.add(row)
    for name, value in payload.model_dump().items():
        setattr(row, name, value.strip() or None if value else None)
    db.commit()
    db.refresh(row)
    return row
