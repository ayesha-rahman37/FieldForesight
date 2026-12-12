"""Honesty-gate tests: every farmer-facing item from dashboard APIs must
carry source_doc + trigger_inputs; outputs must change with live inputs.
"""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.routes.advisory_risk import AdvisoryGenerateRequest, _compute_advisory
from app.services import explainability_service
from app.services.honesty_gate import filter_farmer_items, passes_gate
from app.services.ndvi_service import get_ndvi_for_region


class _FakeQuery:
    def __init__(self, first_value=None, all_value=None):
        self._first = first_value
        self._all = all_value if all_value is not None else []

    def filter(self, *args, **kwargs):
        return self

    def join(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def limit(self, *args, **kwargs):
        return self

    def first(self):
        return self._first

    def all(self):
        return self._all


class _FakeDB:
    def __init__(self, ndvi_entry=None, prediction=None):
        self._ndvi_entry = ndvi_entry
        self._prediction = prediction

    def query(self, model):
        name = getattr(model, "__name__", "")
        if name == "NDVICache":
            return _FakeQuery(first_value=self._ndvi_entry)
        if name == "PredictionHistory":
            return _FakeQuery(first_value=self._prediction)
        if name == "RiskThreshold":
            # H-R1: yield alerts fire only from DB threshold rows.
            row = SimpleNamespace(low_threshold=4.2, medium_threshold=3.4, high_threshold=2.8)
            return _FakeQuery(first_value=row, all_value=[])
        if name == "AgriAlert":
            return _FakeQuery(all_value=[])
        return _FakeQuery(first_value=None, all_value=[])

    def add(self, obj):
        pass

    def commit(self):
        pass

    def rollback(self):
        pass


def _advisory(monkeypatch, **overrides):
    monkeypatch.delenv("ADVISORY_FREE_TEXT_ENABLED", raising=False)
    monkeypatch.delenv("RISK_ENABLE_DEFAULT_PEST_ALERT", raising=False)
    req = AdvisoryGenerateRequest(
        crop=overrides.pop("crop", "Potato"),
        region=overrides.pop("region", "Dhaka"),
        variety=overrides.pop("variety", "BARI_ALU_7"),
        predicted_yield=overrides.pop("predicted_yield", 21.86),
        lower_bound=overrides.pop("lower_bound", 21.5),
        upper_bound=overrides.pop("upper_bound", 22.2),
        **overrides,
    )
    return _compute_advisory(req=req, db=_FakeDB(), current_user=None, persist=False)


# --- walker: every advisory item passes the gate ---

def test_advisory_alerts_all_pass_honesty_gate(monkeypatch):
    stale_ndvi = SimpleNamespace(
        ndvi_value=0.20, vegetation_status="Poor",
        computed_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=90),
    )
    result = _advisory(monkeypatch, predicted_yield=2.0, lower_bound=1.9, upper_bound=2.1)
    assert result.warning_alerts, "expected at least the critical yield alert"
    for alert in result.warning_alerts:
        assert alert.source_doc, alert.id
        assert alert.trigger_inputs, alert.id
        assert passes_gate({
            "id": alert.id,
            "source_doc": alert.source_doc,
            "trigger_inputs": alert.trigger_inputs,
        })
    kept, dropped = filter_farmer_items(
        [a.model_dump() for a in result.warning_alerts], context="test"
    )
    assert dropped == []
    assert len(kept) == len(result.warning_alerts)


def test_advisory_built_from_rules_not_fallback_templates(monkeypatch):
    result = _advisory(monkeypatch, predicted_yield=2.0, lower_bound=1.9, upper_bound=2.1)
    joined = " ".join(
        [result.advisory_text or "", result.precaution_alert or "", *result.action_items]
    )
    # No unsourced fallback-template doses / free-text claims.
    assert "৩০০ গ্রাম" not in joined
    assert "300" not in joined
    assert result.source == "rule_engine"
    assert result.verified is False


def test_advisory_neutral_when_no_gated_alerts(monkeypatch):
    result = _advisory(monkeypatch)  # healthy potato, no alerts expected
    assert result.warning_alerts == [] or all(
        a.source_doc for a in result.warning_alerts
    )
    if not result.warning_alerts:
        assert result.advisory_text == "এই মুহূর্তে কোনো বিশেষ পরামর্শ নেই।"
        assert result.action_items == []


def test_no_general_pest_alert_in_advisory(monkeypatch):
    result = _advisory(monkeypatch, predicted_yield=2.0, lower_bound=1.9, upper_bound=2.1)
    assert all(a.id != "alert-general-pest" for a in result.warning_alerts)


# --- inputs change output ---

def test_advisory_output_changes_with_inputs(monkeypatch):
    low = _advisory(monkeypatch, predicted_yield=2.0, lower_bound=1.9, upper_bound=2.1)
    high = _advisory(monkeypatch, predicted_yield=21.86, lower_bound=21.5, upper_bound=22.2)
    assert [a.id for a in low.warning_alerts] != [a.id for a in high.warning_alerts]
    assert "2.00" in (low.warning_alerts[0].description_en if low.warning_alerts else "")

    drought = _advisory(
        monkeypatch,
        predicted_yield=21.86, lower_bound=21.5, upper_bound=22.2,
        rainfall_adjustment_percent=-30.0,
    )
    assert any(a.id == "alert-sim-drought" for a in drought.warning_alerts)


# --- NDVI freshness ---

def test_ndvi_freshness_labels():
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    old = SimpleNamespace(
        ndvi_value=0.26, vegetation_status="Moderate",
        computed_at=now_naive - timedelta(days=90),
    )
    res_old = get_ndvi_for_region("Dhaka", _FakeDB(ndvi_entry=old))
    assert res_old.fresh is False
    assert res_old.source == "ndvi_cache"

    recent = SimpleNamespace(
        ndvi_value=0.26, vegetation_status="Moderate",
        computed_at=now_naive - timedelta(days=1),
    )
    res_new = get_ndvi_for_region("Dhaka", _FakeDB(ndvi_entry=recent))
    assert res_new.fresh is True


# --- explainability placeholder gate ---

def _prediction():
    return SimpleNamespace(
        id=7, crop="Rice", region="Dhaka", variety="HYV", cropping_type="single"
    )


def test_explainability_placeholder_weather_yields_no_contributions(monkeypatch):
    monkeypatch.setattr(
        explainability_service, "_get_weather_data_for_region",
        lambda region, db=None: (5.0, 25.0, ["rainfall", "temperature"]),
    )
    monkeypatch.setattr(
        explainability_service, "_get_ndvi_data_for_region",
        lambda region, db: (0.4, "Moderate"),
    )
    res = explainability_service.get_explanation(
        7, _FakeDB(prediction=_prediction())
    )
    assert res.contributions is None
    assert res.source_doc is None
    assert "উপাত্ত এখন পাওয়া যাচ্ছে না" in res.summary_text_bn


def test_explainability_real_inputs_yield_contributions(monkeypatch):
    monkeypatch.setattr(
        explainability_service, "_get_weather_data_for_region",
        lambda region, db=None: (5.2, 27.0, []),
    )
    monkeypatch.setattr(
        explainability_service, "_get_ndvi_data_for_region",
        lambda region, db: (0.4, "Moderate"),
    )
    monkeypatch.setattr(
        explainability_service, "generate_llm_text",
        lambda prompt, fallback_text: fallback_text,
    )
    res = explainability_service.get_explanation(
        7, _FakeDB(prediction=_prediction())
    )
    assert res.contributions
    assert set(res.contributions) == {"rainfall", "soil", "temperature"}
    assert res.source_doc
    assert res.trigger_inputs
