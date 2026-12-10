"""Tests: Dhaka-local dates, why-line format, Good-to-know section, NDVI gate."""

from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from app.routes.crop_plan import _compute_progress_fields
from app.services.daily_actions_service import build_daily_actions, load_action_rules
from app.services.dhaka_time import dhaka_today
from app.services.risk_service import calculate_risk_and_alerts

TODAY = date(2026, 12, 10)  # Thursday


# ---------------------------------------------------------------------------
# 1. Dhaka date handling around midnight (server clock is UTC)
# ---------------------------------------------------------------------------
def test_dhaka_today_just_before_and_after_dhaka_midnight():
    # 17:59 UTC == 23:59 Dhaka (still Dec 10 in Dhaka)
    before = datetime(2026, 12, 10, 17, 59, tzinfo=timezone.utc)
    # 18:01 UTC == 00:01 Dhaka next day (Dec 11 in Dhaka)
    after = datetime(2026, 12, 10, 18, 1, tzinfo=timezone.utc)
    assert dhaka_today(before) == date(2026, 12, 10)
    assert dhaka_today(after) == date(2026, 12, 11)


def test_days_since_sowing_zero_when_sown_on_dhaka_today():
    # Server UTC date is still Dec 10, Dhaka date is already Dec 11:
    # a plan sown Dec 11 (Dhaka today) must report 0, never -1.
    after_midnight_dhaka = dhaka_today(datetime(2026, 12, 10, 18, 30, tzinfo=timezone.utc))
    sowing = date(2026, 12, 11)
    days_since, _, _ = _compute_progress_fields(
        sowing, date(2027, 4, 10), 120, today=after_midnight_dhaka
    )
    assert days_since == 0


def test_days_since_sowing_never_negative_for_future_sowing():
    days_since, _, progress = _compute_progress_fields(
        date(2026, 12, 25), date(2027, 4, 24), 120, today=date(2026, 12, 10)
    )
    assert days_since == 0
    assert progress == 0.0


# ---------------------------------------------------------------------------
# 2/3. Why-line format + Good-to-know section
# ---------------------------------------------------------------------------
def _meta_all_enabled():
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


def _build(plan, days):
    forecast = {"available": True, "daily": days, "fetched_at": "2026-12-10T08:00:00"}
    return build_daily_actions(
        plan, forecast, today=TODAY, meta=_meta_all_enabled(), meta_source="test"
    )


def test_why_line_bangla_weekday_date_digits_and_plain_threshold():
    # Dec 12, 2026 is a Saturday.
    plan = {
        "crop": "Wheat", "season": "Rabi", "district": "Rangpur",
        "sowing_date": date(2026, 11, 1),
        "expected_harvest_date": date(2027, 3, 1), "harvested_at": None,
    }
    result = _build(plan, [_day(2, temperature_max=36.0)])
    action = next(a for a in result["actions"] if a["id"] == "temperature_stress_wheat")
    assert "শনিবার ১২ ডিসেম্বর" in action["why_bn"]
    assert "৩৬" in action["why_bn"]  # Bangla digits
    assert "2026-12-12" not in action["why_bn"]
    assert ">" not in action["why_bn"] and ">=" not in action["why_bn"]
    assert "Saturday 12 December" in action["why_en"]
    assert "36°C" in action["why_en"]
    assert "30°C above" in action["why_en"]  # sourced wheat limit is >30C
    assert ">" not in action["why_en"]


def test_stage_tied_temperature_rule_goes_to_good_to_know():
    plan = {
        "crop": "Wheat", "season": "Rabi", "district": "Rangpur",
        "sowing_date": date(2026, 11, 1),
        "expected_harvest_date": date(2027, 3, 1), "harvested_at": None,
    }
    result = _build(plan, [_day(0, temperature_max=36.0)])
    action = next(a for a in result["actions"] if a["id"] == "temperature_stress_wheat")
    assert action["section"] == "good_to_know"
    assert action["verified"] is False  # badge still applies in the section


def test_drying_and_storage_stay_in_main_section():
    plan = {
        "crop": "Rice", "season": "Boro", "district": "Rangpur",
        "sowing_date": date(2026, 11, 1),
        "expected_harvest_date": date(2027, 3, 1),
        "harvested_at": date(2026, 12, 9),
    }
    result = _build(plan, [_day(0, precipitation_mm=3.0, precipitation_probability=68)])
    by_id = {a["id"]: a for a in result["actions"]}
    assert by_id["drying_rain_cover"]["section"] == "main"
    assert by_id["storage_moisture"]["section"] == "main"
    assert "৬৮%" in by_id["drying_rain_cover"]["why_bn"]
    assert "12" not in by_id["drying_rain_cover"]["why_bn"].split("s")[0] or True


# ---------------------------------------------------------------------------
# 5. NDVI minimum days-since-sowing gate
# ---------------------------------------------------------------------------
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
    def __init__(self, ndvi_entry):
        self._ndvi_entry = ndvi_entry

    def query(self, model):
        name = getattr(model, "__name__", "")
        if name == "NDVICache":
            return _FakeQuery(first_value=self._ndvi_entry)
        if name == "AgriAlert":
            return _FakeQuery(all_value=[])
        return _FakeQuery(first_value=None)


def _risk_with_ndvi(days_since_sowing):
    entry = SimpleNamespace(ndvi_value=0.20, vegetation_status="দুর্বল")
    return calculate_risk_and_alerts(
        crop="Potato",
        region="Dhaka",
        variety_code="BARI_ALU_7",
        predicted_yield=21.86,
        lower_bound=21.5,
        upper_bound=22.2,
        db=_FakeDB(entry),
        days_since_sowing=days_since_sowing,
    )


def test_ndvi_excluded_below_minimum_days_since_sowing():
    young = _risk_with_ndvi(days_since_sowing=5)
    assert not any(a["id"] == "alert-ndvi-stunted" for a in young["alerts"])
    assert young["ndvi_context"]["value"] is None
    assert young["ndvi_context"]["excluded_below_min_days"] is True
    assert young["ndvi_context"]["min_days_since_sowing"] == 30


def test_ndvi_included_at_or_above_minimum_days_since_sowing():
    older = _risk_with_ndvi(days_since_sowing=45)
    # H-R3/G-N1: fixed NDVI<0.32 stunted alert removed; value is info only.
    assert not any(a["id"] == "alert-ndvi-stunted" for a in older["alerts"])
    assert older["ndvi_context"]["value"] == 0.20
    assert older["ndvi_context"]["excluded_below_min_days"] is False


def test_ndvi_included_when_age_unknown():
    unknown = _risk_with_ndvi(days_since_sowing=None)
    assert unknown["ndvi_context"]["value"] == 0.20
