from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, func

from app.database import Base


class FarmPlan(Base):
    __tablename__ = "farm_plans"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    inputs = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
