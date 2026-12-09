from sqlalchemy import Column, ForeignKey, Integer, String
from app.database import Base


class AccountProfile(Base):
    __tablename__ = 'account_profiles'
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    display_name = Column(String(80), nullable=True)
    district = Column(String(80), nullable=True)
    bio = Column(String(400), nullable=True)
