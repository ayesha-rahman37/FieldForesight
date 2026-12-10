"""Phase 2 tests: rulebook_service load/list/match + read-only endpoints."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routes.rulebook import router as rulebook_router
from app.services import rulebook_service


@pytest.fixture(scope="module")
def client():
    app = FastAPI()
    app.include_router(rulebook_router, prefix="/api")
    return TestClient(app)


def test_get_and_list_rules():
    rule = rulebook_service.get_rule("A-F3")
    assert rule is not None
    assert rule["enabled"] is True
    assert rulebook_service.get_rule("NOPE-1") is None

    wheat = rulebook_service.list_rules(crop="Wheat", enabled=True)
    assert wheat and any(r["id"] == "C-T5" for r in wheat)
    disabled = rulebook_service.list_rules(enabled=False)
    assert disabled and all(r["enabled"] is False for r in disabled)


def test_endpoints(client):
    res = client.get("/api/rules", params={"crop": "rice", "enabled": "true"})
    assert res.status_code == 200
    body = res.json()
    assert body["count"] > 0
    assert body["rulebook_version"]
    res2 = client.get("/api/rules/A-F3")
    assert res2.status_code == 200
    assert res2.json()["rule"]["id"] == "A-F3"
    assert client.get("/api/rules/ZZ-9").status_code == 404


def test_numeric_match_and_miss():
    hit = rulebook_service.match_rules(
        crop="Wheat", season="Rabi", forecast={"temperature_max": 32.0}
    )
    assert any(m["id"] == "C-T5" for m in hit)
    assert hit[0]["rulebook_version"]
    miss = rulebook_service.match_rules(
        crop="Wheat", season="Rabi", forecast={"temperature_max": 28.0}
    )
    assert not any(m["id"] == "C-T5" for m in miss)


def test_missing_forecast_value_never_matches():
    result = rulebook_service.match_rules(crop="Wheat", season="Rabi", forecast={})
    assert not any(m["id"] == "C-T5" for m in result)
    result_none = rulebook_service.match_rules(crop="Wheat", season="Rabi")
    assert not any(m["id"] == "C-T5" for m in result_none)


def test_disabled_rule_never_matches():
    # A-F2 (potato rain >22mm) is enabled=false in the rulebook.
    result = rulebook_service.match_rules(
        crop="Potato", season="Rabi", forecast={"precipitation_mm": 40.0, "rain_mm": 40.0}
    )
    assert not any(m["id"] == "A-F2" for m in result)


def test_qualitative_and_informational_never_auto_match():
    # A-D1 is qualitative (stage_ids null) -> explicit lookup only.
    result = rulebook_service.match_rules(
        crop="Potato", season="Rabi",
        forecast={"temperature_min": 17.0, "temperature_max": 19.0, "humidity_mean": 98.0},
    )
    assert not any(m["id"] == "A-D1" for m in result)
    assert rulebook_service.get_rule("A-D1") is not None
    # Informational rules (e.g. D-C4 wheat calendar) never auto-match.
    result2 = rulebook_service.match_rules(
        crop="Wheat", season="Rabi", forecast={"temperature_max": 40.0}
    )
    assert not any(m["id"] == "D-C4" for m in result2)


def test_region_keyed_mustard_heat():
    dhaka = rulebook_service.match_rules(
        crop="Mustard", season="Rabi", region="Dhaka", forecast={"tmax_c": 31.0}
    )
    assert any(m["id"] == "C-T7" for m in dhaka)
    dhaka_mild = rulebook_service.match_rules(
        crop="Mustard", season="Rabi", region="Dhaka", forecast={"tmax_c": 29.0}
    )
    assert not any(m["id"] == "C-T7" for m in dhaka_mild)
    other = rulebook_service.match_rules(
        crop="Mustard", season="Rabi", region="Rangpur", forecast={"tmax_c": 31.0}
    )
    assert not any(m["id"] == "C-T7" for m in other)  # other regions need >32
    other_hot = rulebook_service.match_rules(
        crop="Mustard", season="Rabi", region="Rangpur", forecast={"tmax_c": 33.0}
    )
    assert any(m["id"] == "C-T7" for m in other_hot)


def test_variety_scoping_with_synthetic_rule():
    synthetic = [{
        "id": "TEST-1", "section": "TEST", "crop": "rice", "season": "Boro",
        "stage_text": "seedling", "stage_ids": None, "hazard": None,
        "trigger_type": "numeric",
        "condition": {"all": [{"variable": "tmax_c", "op": ">", "value": 30, "unit": "°C"}]},
        "advice_en": "x", "advice_bn": "y", "enabled": True,
        "scope_variety": "BRRI dhan67",
        "source": {"name": "test"}, "verified": False,
    }]
    no_var = rulebook_service.match_rules(
        crop="Rice", season="Boro", forecast={"tmax_c": 35.0}, rules=synthetic,
    )
    assert no_var == []
    wrong_var = rulebook_service.match_rules(
        crop="Rice", season="Boro", variety="BRRI_DHAN_28",
        forecast={"tmax_c": 35.0}, rules=synthetic,
    )
    assert wrong_var == []
    right_var = rulebook_service.match_rules(
        crop="Rice", season="Boro", variety="BRRI dhan67",
        forecast={"tmax_c": 35.0}, rules=synthetic,
    )
    assert [m["id"] for m in right_var] == ["TEST-1"]


def test_stage_at_from_das_windows():
    assert rulebook_service.stage_at("Wheat", "Rabi", 19) == "crown_root"
    assert rulebook_service.stage_at("Wheat", "Rabi", 52) == "heading"
    assert rulebook_service.stage_at("Wheat", "Rabi", 77) == "grain_filling"
    assert rulebook_service.stage_at("Mustard", "Rabi", 22) == "flowering"
    assert rulebook_service.stage_at("Potato", "Rabi", 25) == "stolon"
    # Rice stage splits are null in D-C1..C3 -> no stage derived from days.
    assert rulebook_service.stage_at("Rice", "Boro", 30) is None
    assert rulebook_service.stage_at("Lentil", "Rabi", 30) is None


def test_qualitative_rule_matches_with_explicit_stage():
    # A-D4 (wheat blast, qualitative): explicit stage_id unlocks it.
    matched = rulebook_service.match_rules(crop="Wheat", season="Rabi", stage_id="flowering")
    assert any(m["id"] == "A-D4" for m in matched)
    # Wrong stage does not.
    wrong = rulebook_service.match_rules(crop="Wheat", season="Rabi", stage_id="seedling")
    assert not any(m["id"] == "A-D4" for m in wrong)


def test_heuristics_marked_provisional():
    import json
    from pathlib import Path

    candidates = [
        Path(__file__).resolve().parents[1] / "app/data/risk_heuristics.json",
        Path("/app/app/data/risk_heuristics.json"),
        Path.cwd() / "app/data/risk_heuristics.json",
    ]
    path = next(p for p in candidates if p.exists())
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["verified"] is False
    assert data["source"] is None
    assert data["status"] == "internal_provisional"
    # H-R1/H-R3: fixed yield defaults and NDVI trigger removed (null).
    assert data["yield_threshold_defaults"] is None
    assert data["ndvi_trigger"] is None


def test_kharif1_does_not_match_kharif():
    # Rulebook maize season is "Rabi and Kharif-1"; app vocab has "Kharif".
    result = rulebook_service.match_rules(
        crop="Maize", season="Kharif", forecast={"tmin_c": 5.0}
    )
    assert not any(m["id"] == "C-T9" for m in result)
    result2 = rulebook_service.match_rules(
        crop="Maize", season="Kharif-1", forecast={"tmin_c": 5.0}
    )
    assert any(m["id"] == "C-T9" for m in result2)
