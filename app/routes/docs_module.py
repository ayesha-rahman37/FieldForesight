"""Public showcase and server-enforced admin publishing controls."""
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import JSON, Integer, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.database import Base, get_db
from app.models.user import User
from app.services.auth_service import get_current_admin


class DocsPublication(Base):
    __tablename__ = "docs_publication"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    settings: Mapped[dict] = mapped_column(JSON, nullable=False)
    draft: Mapped[dict | None] = mapped_column(JSON)
    published: Mapped[dict | None] = mapped_column(JSON)


ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)]
SectionText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]{0,39}$")]


class DocsSection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Slug
    title: ShortText
    body: SectionText
    diagram: list[ShortText] = Field(default_factory=list, max_length=4)


class PublicContributor(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: ShortText
    role: ShortText
    # These are explicitly public contact details, never taken from app accounts.
    contact_email: Annotated[str, StringConstraints(pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$", max_length=254)] | None = None
    image_url: Annotated[str, StringConstraints(pattern=r"^https://[^\s]+$", max_length=1200)] | None = None


class DocsContent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sections: list[DocsSection] = Field(default_factory=list, max_length=30)
    contributors: list[PublicContributor] = Field(default_factory=list, max_length=16)

    @model_validator(mode="after")
    def unique_ids(self):
        if len({section.id for section in self.sections}) != len(self.sections):
            raise ValueError("Section IDs must be unique")
        return self


class DocsSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = True
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def ordered_window(self):
        if self.starts_at and self.ends_at and self.starts_at >= self.ends_at:
            raise ValueError("End must be after start")
        return self

    def allows(self, now: datetime) -> bool:
        return self.enabled and (not self.starts_at or self.starts_at <= now) and (
            not self.ends_at or now < self.ends_at
        )


class DocsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=0)
    settings: DocsSettings
    content: DocsContent
    action: Literal["draft", "publish", "visibility"]


router = APIRouter(prefix="/api/docs-module", tags=["Public documentation"])


def prevent_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"


def admin_state(row: DocsPublication | None) -> dict:
    return {
        "revision": row.revision if row else 0,
        "settings": row.settings if row else DocsSettings().model_dump(mode="json"),
        "draft": row.draft if row else None,
        "published": row.published if row else None,
    }


@router.get("")
def published_docs(response: Response, db: Session = Depends(get_db)):
    prevent_cache(response)
    row = db.get(DocsPublication, 1)
    settings = DocsSettings.model_validate(row.settings) if row else DocsSettings()
    if not settings.allows(datetime.now(timezone.utc)):
        raise HTTPException(404, "Documentation is not available", headers={"Cache-Control": "private, no-store"})
    return {"content": row.published if row else None}


@router.get("/admin")
def editable_docs(response: Response, db: Session = Depends(get_db), _admin: User = Depends(get_current_admin)):
    prevent_cache(response)
    return admin_state(db.get(DocsPublication, 1))


@router.put("/admin")
def update_docs(update: DocsUpdate, response: Response, db: Session = Depends(get_db),
                _admin: User = Depends(get_current_admin)):
    prevent_cache(response)
    row = db.scalar(select(DocsPublication).where(DocsPublication.id == 1).with_for_update())
    if update.revision != (row.revision if row else 0):
        raise HTTPException(409, "Documentation changed; reload before saving")
    if row is None:
        row = DocsPublication(id=1, revision=0, settings=DocsSettings().model_dump(mode="json"))
        db.add(row)
    if update.action == "visibility":
        row.settings = update.settings.model_dump(mode="json")
    else:
        row.draft = update.content.model_dump(mode="json")
        if update.action == "publish":
            row.published = row.draft
    row.revision += 1
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Documentation changed; reload before saving") from exc
    return admin_state(row)
