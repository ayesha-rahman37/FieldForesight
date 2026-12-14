"""Tests for Today's Actions (daily_actions_service + API ownership).

Rule thresholds are never invented here: forecasts are synthetic inputs
exercising the sourced thresholds from rulebook/rules.yaml
(decisions section). A disabled (null) rule must never trigger.
"""

from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.services.daily_actions_service import (
    build_daily_actions,
    load_action_rules,
    load_md_rules,
)

TODAY = date(2026, 12, 10)


def _meta():
    """Rule meta with every referenced rule enabled, none verified."""
    meta = {}
    for rule in load_action_rules():
        refs = list(rule.get("rule_refs") or [])
        refs += list((rule.get("rule_refs_by_crop") or {}).values())
        for ref in refs:
            meta[ref] = {
                "rule_id": ref,
                "source_name": f"Test Source {ref}",
                "source_url": "https://example.invalid/rule",
                "enabled": True,
                "verified": False,
            }
    return meta


def _day(offset=0, **overrides):
    day = {
        "date": (TODAY + timedelta(days=offset)).isoformat(),
        "temperature_max": 27.0,
        "temperature_min": 21.0,
        "precipitation_mm": 0.0,
        "precipitation_probability": 10,
        "humidity_mean": 60.0,
        "wind_speed_max": 5.0,
    }
    day.update(overrides)
    return day


def _forecast(days):
    return {"available": True, "daily": days, "fetched_at": "2026-12-10T08:00:00"}


def _plan(**overrides):
    plan = {
        "crop": "Rice",
        "season": "Boro",
        "district": "Rangpur",
        "sowing_date": date(2026, 11, 1),
        "expected_harvest_date": date(2027, 3, 1),
        "harvested_at": None,
    }
    plan.update(overrides)
    return plan


def _ids(result):
    return [a["id"] for a in result["actions"]]


def _build(plan, forecast):
    return build_daily_actions(
        plan, forecast, today=TODAY, meta=_meta(), meta_source="test"
    )


# --- each enabled rule type triggers on matching forecast, not on mild ---

def test_potato_late_blight_disabled_source_humidity_wet_days_null():
    # A-D1 source: RH = null, wet days = null -> disabled (safer option);
    # a temperature-only trigger is not supported by the source.
    plan = _plan(crop="Potato", season="Rabi")
    hit = _build(plan, _forecast([_day(0, temperature_min=17.0, temperature_max=19.0, humidity_mean=98.0)]))
    assert "potato_late_blight_weather" not in _ids(hit)


def test_rice_neck_blast_disabled_source_wet_days_null():
    # A-D3 source: wet days = null -> disabled even when RH/temp match.
    hit = _build(_plan(), _forecast([_day(0, humidity_mean=95.0, temperature_max=27.0, temperature_min=26.0)]))
    assert "rice_neck_blast_weather" not in _ids(hit)


def test_temperature_stress_rules_trigger_and_not_on_mild():
    wheat = _build(_plan(crop="Wheat", season="Rabi"), _forecast([_day(0, temperature_max=31.0)]))
    assert "temperature_stress_wheat" in _ids(wheat)
    wheat_mild = _build(_plan(crop="Wheat", season="Rabi"), _forecast([_day(0, temperature_max=28.0)]))
    assert "temperature_stress_wheat" not in _ids(wheat_mild)

    potato = _build(_plan(crop="Potato", season="Rabi"), _forecast([_day(0, temperature_max=26.0)]))
    assert "temperature_stress_potato" in _ids(potato)

    lentil = _build(_plan(crop="Lentil", season="Rabi"), _forecast([_day(0, temperature_min=8.0)]))
    assert "temperature_stress_lentil" in _ids(lentil)

    maize = _build(_plan(crop="Maize", season="Rabi"), _forecast([_day(0, temperature_max=36.0)]))
    assert "temperature_stress_maize" in _ids(maize)

    rice_heat = _build(_plan(), _forecast([_day(0, temperature_max=35.0)]))
    assert "rice_boro_flowering_heat" in _ids(rice_heat)


def test_harvest_before_rain_disabled_no_sourced_rain_threshold():
    # No sourced rain amount exists for harvesting before rain; the rule
    # stays disabled (never triggers on "any rain > 0 mm").
    plan = _plan(expected_harvest_date=date(2026, 12, 9))
    hit = _build(plan, _forecast([_day(1, precipitation_mm=4.0, precipitation_probability=68)]))
    assert "harvest_before_rain" not in _ids(hit)


def test_haor_window_triggers_in_window_only():
    # TODAY = 2026-12-10 is outside 03-20..04-15; use a March date via today param.
    meta = _meta()
    march = date(2027, 3, 25)
    plan = _plan(expected_harvest_date=date(2027, 3, 30))
    result_dec = _build(plan, _forecast([_day(0)]))
    assert "haor_flash_flood_window" not in _ids(result_dec)


def test_haor_rule_restricted_to_haor_districts():
    meta = _meta()
    march = date(2027, 3, 25)
    haor_plan = _plan(district="Sunamganj", expected_harvest_date=date(2027, 3, 30))
    result = build_daily_actions(haor_plan, _forecast([_day(0)]), today=march, meta=meta, meta_source="test")
    assert "haor_flash_flood_window" in _ids(result)

    non_haor_plan = _plan(district="Rangpur", expected_harvest_date=date(2027, 3, 30))
    result2 = build_daily_actions(non_haor_plan, _forecast([_day(0)]), today=march, meta=meta, meta_source="test")
    assert "haor_flash_flood_window" not in _ids(result2)


# --- disabled rules never trigger ---

def test_disabled_fertilizer_rule_never_triggers_even_with_heavy_rain():
    plan = _plan(crop="Potato", season="Rabi")
    result = _build(plan, _forecast([_day(0, precipitation_mm=40.0, precipitation_probability=95)]))
    assert "fertilizer_rain_potato" not in _ids(result)
    assert "fertilizer_rain_general" not in _ids(result)
    assert result["rules_disabled_count"] >= 1


def test_disabled_irrigation_and_spraying_never_trigger():
    result = _build(_plan(), _forecast([_day(0, precipitation_mm=25.0, wind_speed_max=40.0)]))
    assert "irrigation_skip_rain" not in _ids(result)
    assert "spraying_rain_wind" not in _ids(result)


# --- harvest gating ---

def test_drying_and_storage_only_after_harvested_at():
    rain = _forecast([_day(0, precipitation_mm=3.0)])
    before = _build(_plan(), rain)
    assert "drying_rain_cover" not in _ids(before)
    assert "storage_moisture" not in _ids(before)

    after = _build(_plan(harvested_at=date(2026, 12, 9)), rain)
    assert "drying_rain_cover" in _ids(after)
    assert "storage_moisture" in _ids(after)


def test_input_rules_do_not_apply_after_harvest():
    plan = _plan(crop="Potato", season="Rabi", harvested_at=date(2026, 12, 9))
    result = _build(plan, _forecast([_day(0, temperature_max=30.0)]))
    assert "temperature_stress_potato" not in _ids(result)


def test_storage_wording_is_check_dry_reminder_not_moisture_claim():
    result = _build(_plan(harvested_at=date(2026, 12, 9)), _forecast([_day(0)]))
    action = next(a for a in result["actions"] if a["id"] == "storage_moisture")
    assert action["advice_en"] == "Store only after checking that the grain is dry."
    assert "যাচাই করে" in action["advice_bn"]
    assert "%" not in action["advice_en"]


def test_enabled_disabled_counts_reflect_disabled_rules():
    result = _build(_plan(), _forecast([_day(0)]))
    assert result["rules_enabled_count"] == 8
    assert result["rules_disabled_count"] == 7


# --- forecast unavailable / no plan ---

def test_forecast_unavailable_no_weather_actions_and_message():
    result = _build(_plan(), None)
    assert result["forecast_available"] is False
    assert result["actions"] == []
    assert result["message_bn"] == "পূর্বাভাস এখন পাওয়া যাচ্ছে না"

    unavailable = {"available": False, "daily": [], "fetched_at": None}
    result2 = _build(_plan(harvested_at=date(2026, 12, 9)), unavailable)
    # Only the non-weather storage action may remain.
    assert _ids(result2) == ["storage_moisture"]
    assert result2["message_bn"] == "পূর্বাভাস এখন পাওয়া যাচ্ছে না"


def test_no_crop_plan_empty_list_and_message():
    result = build_daily_actions(None, _forecast([_day(0)]), today=TODAY, meta=_meta(), meta_source="test")
    assert result["actions"] == []
    assert "বপনের তারিখ" in result["message_bn"]


# --- wording: possibility, never certainty ---

CERTAINTY_WORDS = [
    "will rain", "will be raining", "will happen", "definitely",
    "বৃষ্টি হবে", "অবশ্যই বৃষ্টি", "নিশ্চিত বৃষ্টি",
]


def test_no_certainty_wording_in_generated_texts():
    scenarios = [
        _build(_plan(crop="Wheat", season="Rabi"), _forecast([_day(0, temperature_max=33.0)])),
        _build(_plan(crop="Maize", season="Rabi"), _forecast([_day(0, temperature_max=36.0)])),
        _build(_plan(harvested_at=date(2026, 12, 9)), _forecast([_day(0, precipitation_mm=2.0, precipitation_probability=68)])),
        _build(_plan(crop="Lentil", season="Rabi"), _forecast([_day(0, temperature_min=8.0)])),
    ]
    texts = []
    for result in scenarios:
        assert result["actions"], "scenario should produce at least one action"
        for action in result["actions"]:
            for key in ("title_bn", "title_en", "advice_bn", "advice_en", "why_bn", "why_en"):
                if action.get(key):
                    texts.append(action[key])
    assert texts
    for text in texts:
        for banned in CERTAINTY_WORDS:
            assert banned not in text.lower(), f"certainty wording {banned!r} in: {text}"


def test_every_action_carries_source_and_unverified():
    result = _build(_plan(crop="Wheat", season="Rabi"), _forecast([_day(0, temperature_max=33.0)]))
    assert result["actions"]
    for action in result["actions"]:
        assert action["source_doc"]
        assert action["verified"] is False
        assert action["verified_by"] is None


# --- md fallback loader ---

def test_stage_timing_fields_present_on_every_rule():
    from app.services.daily_actions_service import action_section

    rules = {r["id"]: r for r in load_action_rules()}
    for rule in rules.values():
        assert "stage_timing_source" in rule
        assert "stage_timing_note" in rule
    # Judgement-based stage flags: null source + officer-confirmation note.
    for rid in ("temperature_stress_wheat", "temperature_stress_potato",
                "temperature_stress_lentil", "temperature_stress_maize",
                "rice_boro_flowering_heat"):
        assert rules[rid]["stage_timing_source"] is None
        assert rules[rid]["stage_timing_note"] == (
            "assumed by developer, needs agriculture officer confirmation"
        )
        assert action_section(rules[rid]) == "good_to_know"
    # Sourced/event-based timing stays in the main list.
    assert rules["drying_rain_cover"]["stage_timing_source"]
    assert action_section(rules["drying_rain_cover"]) == "main"
    assert action_section(rules["haor_flash_flood_window"]) == "main"
    assert action_section(rules["storage_moisture"]) == "main"


def test_drying_trigger_description_and_possibility_wording():
    from app.services.daily_actions_service import trigger_description

    rules = {r["id"]: r for r in load_action_rules()}
    drying = rules["drying_rain_cover"]
    assert trigger_description(drying) == (
        "any precipitation in the forecast; threshold not sourced"
    )
    assert "possibility" in drying["advice_en"].lower()

    result = _build(
        _plan(harvested_at=date(2026, 12, 9)),
        _forecast([_day(0, precipitation_mm=2.0)]),
    )
    action = next(a for a in result["actions"] if a["id"] == "drying_rain_cover")
    assert action["verified"] is False
    assert action["section"] == "main"


def test_rulebook_yaml_fallback_meta():
    from pathlib import Path

    candidates = [
        Path(__file__).resolve().parents[1] / "rulebook" / "rules.yaml",
        Path.cwd() / "rulebook" / "rules.yaml",
    ]
    yaml_path = next((p for p in candidates if p.exists()), None)
    if yaml_path is None:
        pytest.skip("rulebook/rules.yaml not present in this environment")
    rules = load_md_rules(yaml_path)  # backwards-compatible alias
    assert len(rules) == 137
    assert rules["A-F2"]["enabled"] is False
    assert rules["A-F3"]["enabled"] is True
    assert rules["A-F3"]["verified"] is False
    assert "BAMIS Boro" in rules["A-F3"]["source_name"]


# --- API ownership ---

def _make_client(monkeypatch, owned_crop=None):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.database import Base, get_db
    from app.models.crop_plan import CropPlan
    from app.models.user import User
    from app.routes.daily_actions import router
    from app.services import daily_actions_service
    from app.services.auth_service import get_current_user

    from sqlalchemy.pool import StaticPool

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    # users.role_id references roles.id; create the roles table too.
    from app.models.role import Role

    Base.metadata.create_all(engine, tables=[Role.__table__, User.__table__, CropPlan.__table__])
    Session = sessionmaker(bind=engine)
    db = Session()

    db.add(Role(id=1, name="farmer"))
    db.commit()
    user_a = User(id=1, username="a", email="a@example.com", password_hash="x", role_id=1)
    user_b_id = 2
    db.add(user_a)
    db.commit()

    # User model column names vary; only ids/user_id matter for ownership.
    plan_b = CropPlan(
        user_id=user_b_id, crop="Rice", district="Rangpur",
        variety_code="BRRI_DHAN_28", season="Boro",
        sowing_date=date(2026, 11, 1), expected_harvest_date=date(2027, 3, 1),
        is_active=True,
    )
    db.add(plan_b)
    db.commit()
    plan_b_id = plan_b.id
    if owned_crop:
        db.add(CropPlan(
            user_id=user_a.id, crop=owned_crop, district="Rangpur",
            variety_code="HYV", season="Rabi", sowing_date=date(2026, 11, 1),
            expected_harvest_date=date(2027, 3, 1), is_active=True,
        ))
        db.commit()

    async def fake_forecast(region, days=None, db=None):
        if owned_crop:
            return {"available": False, "daily": [], "fetched_at": None}
        return {"available": True, "daily": [_day(0)], "fetched_at": "2026-12-10T08:00:00", "region": region}

    import app.routes.daily_actions as route_mod
    monkeypatch.setattr(route_mod, "fetch_weather_forecast", fake_forecast)
    monkeypatch.setattr(daily_actions_service, "load_graph_rules", lambda: None)

    app = FastAPI()
    app.include_router(router, prefix="/api")

    def override_db():
        session = Session()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
    return TestClient(app), plan_b_id


def test_user_cannot_read_another_users_plan(monkeypatch):
    client, plan_b_id = _make_client(monkeypatch)
    res = client.get("/api/daily-actions", params={"plan_id": plan_b_id})
    assert res.status_code == 404


def test_create_crop_plan_with_exact_ui_payload_succeeds(monkeypatch):
    """Regression: the frontend sends no `season` (auto-detected server-side).

    Previously CropPlanCreate required season, so the exact UI payload
    returned 422 {loc: [body, season], msg: Field required} and the
    frontend set that array as an error string -> React crash.
    """
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy.pool import StaticPool

    from app.database import Base, get_db
    from app.models.crop_plan import CropPlan
    from app.models.crop_variety import CropVariety
    from app.models.role import Role
    from app.models.user import User
    from app.routes.crop_plan import router as crop_plan_router
    from app.services.auth_service import get_current_user

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine,
        tables=[Role.__table__, User.__table__, CropPlan.__table__, CropVariety.__table__],
    )
    Session = sessionmaker(bind=engine)
    db = Session()
    db.add(Role(id=1, name="farmer"))
    user = User(id=1, username="a", email="a@example.com", password_hash="x", role_id=1)
    db.add(user)
    db.commit()

    app = FastAPI()
    app.include_router(crop_plan_router, prefix="/api")

    def override_db():
        session = Session()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)

    # Exact payload ParametersCard.handleSaveCropPlan sends (no season).
    res = client.post(
        "/api/crop-plan",
        json={
            "crop": "Rice",
            "district": "Rangpur",
            "variety_code": "BRRI_DHAN_28",
            "sowing_date": "2026-11-01",
            "is_active": True,
        },
    )
    assert res.status_code == 201, res.text
    assert res.json()["season"] == "Boro"  # auto-detected for November rice


def test_owner_can_read_daily_actions(monkeypatch):
    client, _ = _make_client(monkeypatch)
    # No plan_id: user A has no plans -> empty list + message, HTTP 200.
    res = client.get("/api/daily-actions")
    assert res.status_code == 200
    body = res.json()
    assert body["actions"] == []
    assert body["message_bn"]
    assert body["rules_enabled_count"] > 0


def test_owned_plan_gets_bilingual_general_guidance_even_without_forecast(monkeypatch):
    client, _ = _make_client(monkeypatch, owned_crop="Potato")
    response = client.get("/api/daily-actions")
    assert response.status_code == 200
    body = response.json()
    assert body["forecast_available"] is False
    assert body["actions"] == []
    assert body["message_en"] == "Forecast is currently unavailable"
    guidance = body["general_guidance"]
    assert "কন্দ" in guidance["text_bn"] and "tubers" in guidance["text_en"]
    assert guidance["source_url"] == "https://www.bamis.gov.bd/en/thresholds/1/all/52/"


def test_general_guidance_does_not_replace_timed_actions():
    today = date(2027, 3, 25)
    plan = _plan(district="Sunamganj", expected_harvest_date=date(2027, 3, 30))
    day = _day(0, date=today.isoformat())
    hit = build_daily_actions(plan, _forecast([day]), today=today, meta=_meta(), meta_source="test")
    assert "haor_flash_flood_window" in _ids(hit)
    assert hit["general_guidance"] is None


@pytest.mark.parametrize("plan", [None, _plan(crop="Unknown"), _plan(harvested_at=TODAY)])
def test_general_guidance_not_shown_without_applicable_plan(plan):
    assert _build(plan, None).get("general_guidance") is None
