"""Grounded advisory tests: LLM writes ONLY from matched rules.

Covers: valid grounded output passes; invented number / invented
chemical / missing-or-unknown rule id are rejected with VERBATIM rule
text shown instead; no matched rules -> LLM never called, neutral line.
No live LLM calls: _call_llm is mocked.
"""

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.services import grounded_advisory_service as gas

RULES = [
    {
        "id": "C-T5",
        "advice_en": "Warn above 30 C at flowering to grain formation; no frost or fog rule is set.",
        "advice_bn": "ফুল থেকে দানা তৈরির সময় ৩০ ডিগ্রির বেশি হলে সতর্ক করুন; হিম বা কুয়াশার নিয়ম ঠিক করা নেই।",
        "condition_text": "maximum temperature > 30 C warning",
        "condition_values": [{"variable": "tmax_c", "op": ">", "threshold": 30, "unit": "°C", "actual": 32.5}],
        "source": {"name": "BAMIS Crop Weather Calendar of Wheat", "url": None},
        "verified": False,
    },
    {
        "id": "A-F5",
        "advice_en": "Apply basal urea 150-175 kg/ha at land preparation.",
        "advice_bn": "জমি তৈরির সময় মূল সার হিসাবে ইউরিয়া ১৫০-১৭৫ kg/ha দিন।",
        "condition_text": "basal urea 150-175 kg/ha",
        "condition_values": [],
        "source": {"name": "BAMIS wheat page", "url": "https://example.test/wheat"},
        "verified": False,
    },
]

CTX = {
    "crop": "Wheat",
    "district": "Dhaka",
    "season": "Rabi",
    "stage_id": "flowering",
    "days_since_sowing": 52,
    "forecast": {"tmax_c": 32.5, "tmin_c": 18.0},
    "yield": {
        "predicted_yield_t_ha": 3.42,
        "lower_bound_t_ha": 3.1,
        "upper_bound_t_ha": 3.7,
        "reliability_label": "medium",
    },
}


def _mock_llm(monkeypatch, payload):
    calls = {"n": 0}

    def fake(prompt_user):
        calls["n"] += 1
        return json.dumps(payload, ensure_ascii=False), "groq", "test-model"

    monkeypatch.setattr(gas, "_call_llm", fake)
    return calls


def test_valid_grounded_output_passes(monkeypatch):
    calls = _mock_llm(monkeypatch, {
        "do_items": [{"text": "৩০ ডিগ্রির বেশি তাপমাত্রা হলে সতর্ক থাকুন।", "rule_ids": ["C-T5"]}],
        "dont_items": [{"text": "হিমের জন্য আলাদা নিয়ম ধরে নেবেন না।", "rule_ids": ["C-T5"]}],
    })
    out = gas.generate_grounded_advisory(RULES, CTX)
    assert calls["n"] == 1
    assert out["source"] == "llm" and out["is_fallback"] is False
    kinds = [(i["kind"], i["rule_ids"]) for i in out["items"]]
    assert kinds == [("do", ["C-T5"]), ("dont", ["C-T5"])]
    assert out["items"][0]["sources"][0]["name"] == "BAMIS Crop Weather Calendar of Wheat"
    assert out["items"][0]["verified"] is False


def test_invented_number_rejected_verbatim_shown(monkeypatch):
    _mock_llm(monkeypatch, {
        "do_items": [{"text": "ফলন ৯৯৯ টন/হেক্টর হবে, ৩০ ডিগ্রি হলে সতর্ক করুন।", "rule_ids": ["C-T5"]}],
        "dont_items": [],
    })
    out = gas.generate_grounded_advisory(RULES, CTX)
    assert out["source"] == "rule_engine" and out["is_fallback"] is True
    # Verbatim rule advice, not the LLM sentence.
    assert out["items"][0]["text"] == RULES[0]["advice_bn"]


def test_invented_chemical_rejected(monkeypatch):
    _mock_llm(monkeypatch, {
        "do_items": [{"text": "কার্বোফুরান ৫০ গ্রাম প্রয়োগ করুন।", "rule_ids": ["C-T5"]}],
        "dont_items": [],
    })
    out = gas.generate_grounded_advisory(RULES, CTX)
    assert out["is_fallback"] is True
    assert all("কার্বোফুরান" not in i["text"] for i in out["items"])


def test_chemical_present_in_rule_text_allowed(monkeypatch):
    _mock_llm(monkeypatch, {
        "do_items": [{"text": "ইউরিয়া ১৫০-১৭৫ kg/ha হিসাবে দিন।", "rule_ids": ["A-F5"]}],
        "dont_items": [],
    })
    out = gas.generate_grounded_advisory(RULES, CTX)
    assert out["source"] == "llm"


def test_missing_or_unknown_rule_id_rejected(monkeypatch):
    _mock_llm(monkeypatch, {
        "do_items": [{"text": "সতর্ক থাকুন।", "rule_ids": []}],
        "dont_items": [],
    })
    assert gas.generate_grounded_advisory(RULES, CTX)["is_fallback"] is True

    _mock_llm(monkeypatch, {
        "do_items": [{"text": "সতর্ক থাকুন।", "rule_ids": ["Z-Z9"]}],
        "dont_items": [],
    })
    assert gas.generate_grounded_advisory(RULES, CTX)["is_fallback"] is True


def test_no_matched_rules_never_calls_llm():
    with pytest.raises(ValueError):
        gas.generate_grounded_advisory([], CTX)


# ---------------------------------------------------------------------------
# Route level: _compute_advisory wiring
# ---------------------------------------------------------------------------

class _FakeQuery:
    def __init__(self, first_value=None, all_value=None):
        self._first, self._all = first_value, (all_value or [])

    def filter(self, *a, **k): return self
    def join(self, *a, **k): return self
    def order_by(self, *a, **k): return self
    def limit(self, *a, **k): return self
    def first(self): return self._first
    def all(self): return self._all


class _FakeDB:
    def __init__(self, forecast_row=None):
        self._forecast_row = forecast_row

    def query(self, model):
        name = getattr(model, "__name__", "")
        if name == "WeatherForecastCache":
            return _FakeQuery(first_value=self._forecast_row)
        if name == "RiskThreshold":
            row = SimpleNamespace(low_threshold=4.2, medium_threshold=3.4, high_threshold=2.8)
            return _FakeQuery(first_value=row)
        return _FakeQuery(first_value=None, all_value=[])

    def add(self, obj): pass
    def commit(self): pass
    def rollback(self): pass
    def refresh(self, obj): pass


def _forecast_row(tmax=31.0):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    return SimpleNamespace(
        region="Dhaka", fetched_at=now,
        forecast_data=json.dumps([{
            "date": "2026-12-10", "temperature_max": tmax, "temperature_min": 15.0,
            "temperature_mean": 23.0, "precipitation_mm": 0.0,
            "precipitation_probability": 10, "humidity_mean": 60.0, "wind_speed_max": 12.0,
        }]),
    )


def test_route_no_matched_rules_no_llm_call_neutral(monkeypatch):
    from app.routes.advisory_risk import AdvisoryGenerateRequest, _compute_advisory

    monkeypatch.setenv("ADVISORY_FREE_TEXT_ENABLED", "true")
    calls = _mock_llm(monkeypatch, {"do_items": [{"text": "x", "rule_ids": ["C-T7"]}], "dont_items": []})
    req = AdvisoryGenerateRequest(crop="Rice", region="Dhaka", variety="HYV",
                                  predicted_yield=5.0, lower_bound=4.8, upper_bound=5.2)
    res = _compute_advisory(req=req, db=_FakeDB(), current_user=None, persist=False)
    assert calls["n"] == 0
    assert res.advisory_text == "এই মুহূর্তে কোনো বিশেষ পরামর্শ নেই।"
    assert res.advisory_rule_items == []
    assert res.rulebook_advice_en == []
    assert res.general_guidance is not None
    assert "ধান" in res.general_guidance.text_bn
    assert "rice" in res.general_guidance.text_en
    assert res.general_guidance.source_url.startswith("https://www.bamis.gov.bd/")


def test_route_matched_rule_grounded_llm(monkeypatch):
    from app.routes.advisory_risk import AdvisoryGenerateRequest, _compute_advisory

    monkeypatch.setenv("ADVISORY_FREE_TEXT_ENABLED", "true")
    _mock_llm(monkeypatch, {
        "do_items": [{"text": "৩০ ডিগ্রির বেশি গরম হলে সতর্ক থাকুন।", "rule_ids": ["C-T7"]}],
        "dont_items": [],
    })
    req = AdvisoryGenerateRequest(crop="Mustard", region="Dhaka", variety="HYV",
                                  predicted_yield=1.2, lower_bound=1.1, upper_bound=1.3,
                                  season="Rabi")
    res = _compute_advisory(req=req, db=_FakeDB(_forecast_row()), current_user=None, persist=False)
    assert res.source == "llm" and res.provider == "groq"
    assert res.general_guidance is None
    assert "C-T7" in res.rule_ids
    assert res.advisory_rule_items and res.advisory_rule_items[0].rule_ids == ["C-T7"]
    assert res.advisory_rule_items[0].sources
    assert res.action_items == ["৩০ ডিগ্রির বেশি গরম হলে সতর্ক থাকুন।"]
    from app.services import rulebook_service

    rule = rulebook_service.get_rule("C-T7")
    assert res.rulebook_advice_en == [rule["advice_en"]]
    assert res.rulebook_advice_en != res.action_items
