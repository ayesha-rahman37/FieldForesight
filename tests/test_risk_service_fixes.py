"""Tests for the two risk_service fixes:

1. Default pest alert is behind RISK_ENABLE_DEFAULT_PEST_ALERT (default off).
2. Yield alert descriptions state forecast + limit (no "agronomic normal").
"""

from types import SimpleNamespace

import pytest

from app.services.risk_service import calculate_risk_and_alerts


class _FakeQuery:
    def __init__(self, first_value=None, all_value=None):
        self._first = first_value
        self._all = all_value if all_value is not None else []

    def filter(self, *args, **kwargs):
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
    """Minimal stand-in with a team-provisional RiskThreshold row.

    H-R1 removed the code defaults (4.2/3.4/2.8): yield alerts now fire
    only from DB threshold rows. Pass with_thresholds=False to simulate
    a crop with no DB row.
    """

    def __init__(self, with_thresholds=True):
        self.with_thresholds = with_thresholds

    def query(self, model):
        if self.with_thresholds and getattr(model, "__name__", "") == "RiskThreshold":
            row = SimpleNamespace(low_threshold=4.2, medium_threshold=3.4, high_threshold=2.8)
            return _FakeQuery(first_value=row, all_value=[])
        return _FakeQuery(first_value=None, all_value=[])


def _run(**overrides):
    kwargs = dict(
        crop="Potato",
        region="Dhaka",
        variety_code="BARI_ALU_7",
        predicted_yield=21.86,
        lower_bound=21.5,
        upper_bound=22.2,
        db=_FakeDB(),
    )
    kwargs.update(overrides)
    return calculate_risk_and_alerts(**kwargs)


def _alert(result, alert_id):
    return next((a for a in result["alerts"] if a["id"] == alert_id), None)


# --- 1. default pest alert flag ---

def test_no_default_pest_alert_by_default(monkeypatch):
    monkeypatch.delenv("RISK_ENABLE_DEFAULT_PEST_ALERT", raising=False)
    result = _run()
    # No real pest alert was generated for this healthy potato case...
    assert not any(a["category"] == "pest" for a in result["alerts"])
    # ...and the unconditional default pest alert must not appear.
    assert _alert(result, "alert-general-pest") is None


def test_default_pest_alert_reenabled_by_flag(monkeypatch):
    monkeypatch.setenv("RISK_ENABLE_DEFAULT_PEST_ALERT", "true")
    result = _run()
    assert _alert(result, "alert-general-pest") is not None


# --- 2. yield alert wording with real numbers ---

def test_critical_yield_alert_states_forecast_and_limit():
    result = _run(predicted_yield=2.0, lower_bound=1.9, upper_bound=2.1)
    alert = _alert(result, "alert-yield-critical")
    assert alert is not None
    assert "2.00" in alert["description_en"]
    assert "2.80" in alert["description_en"]  # DB-row critical limit (H-R1)
    assert "agronomic normal" not in alert["description_en"]
    # Bangla text uses Bangla digits and the real limit; the old
    # numberless "much below normal" phrasing is gone.
    assert "২.০০" in alert["description_bn"]
    assert "২.৮০" in alert["description_bn"]
    assert "স্বাভাবিকের চেয়ে অনেক কম" not in alert["description_bn"]


def test_moderate_yield_alert_states_forecast_and_limit():
    result = _run(predicted_yield=3.0, lower_bound=2.9, upper_bound=3.1)
    alert = _alert(result, "alert-yield-moderate")
    assert alert is not None
    assert "3.00" in alert["description_en"]
    assert "3.40" in alert["description_en"]  # DB-row medium limit (H-R1)
    assert "agronomic normal" not in alert["description_en"]
    assert "৩.০০" in alert["description_bn"]
    assert "৩.৪০" in alert["description_bn"]


def test_no_yield_alert_without_db_threshold_row():
    # H-R1/G-Y1a/G-Y1b: no fixed defaults, no invented deficit %.
    result = _run(predicted_yield=2.0, lower_bound=1.9, upper_bound=2.1, db=_FakeDB(with_thresholds=False))
    assert _alert(result, "alert-yield-critical") is None
    assert _alert(result, "alert-yield-moderate") is None


def test_no_farmer_alert_from_forecast_spread():
    # H-R5/G-U1: spread is information/internal score only, never an alert.
    result = _run(predicted_yield=10.0, lower_bound=7.0, upper_bound=11.0)
    assert _alert(result, "alert-uncertainty-spread") is None
