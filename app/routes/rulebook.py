"""Read-only rulebook endpoints: GET /api/rules, GET /api/rules/{id}."""

from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from app.services import rulebook_service

router = APIRouter(tags=["Rulebook"])


@router.get("/rules")
def list_rules(
    crop: Optional[str] = Query(None),
    season: Optional[str] = Query(None),
    section: Optional[str] = Query(None),
    enabled: Optional[bool] = Query(None),
    trigger_type: Optional[str] = Query(None),
    hazard: Optional[str] = Query(None),
):
    rules = rulebook_service.list_rules(
        crop=crop,
        season=season,
        section=section,
        enabled=enabled,
        trigger_type=trigger_type,
        hazard=hazard,
    )
    return {"rules": rules, "count": len(rules), "rulebook_version": rulebook_service.rulebook_version()}


@router.get("/rules/{rule_id}")
def get_rule(rule_id: str):
    rule = rulebook_service.get_rule(rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found")
    return {"rule": rule, "rulebook_version": rulebook_service.rulebook_version()}
