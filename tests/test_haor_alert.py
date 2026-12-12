import pytest
from datetime import date
from app.services.haor_alert_service import (
    evaluate_haor_alert,
    _to_bangla_digits,
    _format_date_bangla,
    _HAOR_DISTRICTS,
    _APPLICABLE_CROPS,
    _APPLICABLE_SEASONS,
    _CAUTION_DAYS,
    _HEAVY_RAIN_THRESHOLD,
)


class TestBanglaDigits:
    def test_to_bangla_digits(self):
        assert _to_bangla_digits(0) == "০"
        assert _to_bangla_digits(10) == "১০"
        assert _to_bangla_digits(105) == "১০৫"
        assert _to_bangla_digits(365) == "৩৬৫"

    def test_format_date_bangla(self):
        d = date(2026, 4, 10)
        assert _format_date_bangla(d) == "১০ এপ্রিল"
        d2 = date(2026, 3, 20)
        assert _format_date_bangla(d2) == "২০ মার্চ"


class TestConfigValues:
    """Verify config values come from docs/code, not invented."""

    def test_haor_districts_from_risk_service(self):
        """Haor districts reused from risk_service.py HAOR_FLOOD_REGIONS."""
        assert "Sylhet" in _HAOR_DISTRICTS
        assert "Sunamganj" in _HAOR_DISTRICTS
        assert "Netrokona" in _HAOR_DISTRICTS
        assert "Kishoreganj" in _HAOR_DISTRICTS
        assert "Habiganj" in _HAOR_DISTRICTS
        assert "Moulvibazar" in _HAOR_DISTRICTS
        assert "Dhaka" not in _HAOR_DISTRICTS

    def test_applicable_crop_and_season(self):
        assert _APPLICABLE_CROPS == ["Rice"]
        assert _APPLICABLE_SEASONS == ["Boro"]

    def test_caution_days_null_not_invented(self):
        """caution_days is null because not found in docs — rule skipped."""
        assert _CAUTION_DAYS is None

    def test_heavy_rain_threshold_null_not_invented(self):
        """heavy_rain_threshold is null because not found in docs."""
        assert _HEAVY_RAIN_THRESHOLD is None


class TestHaorAlert:
    def test_harvest_inside_window_high(self):
        """Sylhet Boro rice with harvest inside flood window → high alert."""
        plan = {
            "crop": "Rice",
            "season": "Boro",
            "district": "Sylhet",
            "expected_harvest_date": "2027-04-10",  # Inside Mar 20 - Apr 15
        }
        alert = evaluate_haor_alert(plan)
        assert alert is not None
        assert alert.level == "high"
        assert alert.category == "climate"
        assert alert.verified is False
        assert alert.source_doc is not None
        assert "১০ এপ্রিল" in alert.reason_bn
        assert "আকস্মিক বন্যার ঝুঁকির সময়ের মধ্যে পড়ছে" in alert.reason_bn
        assert "সম্ভাবনা" in alert.title_bn

    def test_harvest_inside_window_sunamganj(self):
        """Sunamganj Boro rice with harvest inside window → high alert."""
        plan = {
            "crop": "Rice",
            "season": "Boro",
            "district": "Sunamganj",
            "expected_harvest_date": "2027-03-25",  # Inside window
        }
        alert = evaluate_haor_alert(plan)
        assert alert is not None
        assert alert.level == "high"
        assert "সুনামগঞ্জ" in alert.reason_bn or "২৫ মার্চ" in alert.reason_bn

    def test_harvest_before_window_no_alert(self):
        """Harvest before window start → no alert (caution_days is null)."""
        plan = {
            "crop": "Rice",
            "season": "Boro",
            "district": "Sylhet",
            "expected_harvest_date": "2027-03-01",  # Before Mar 20
        }
        alert = evaluate_haor_alert(plan)
        assert alert is None

    def test_harvest_after_window_end_no_alert(self):
        """Harvest after window end → no alert."""
        plan = {
            "crop": "Rice",
            "season": "Boro",
            "district": "Sylhet",
            "expected_harvest_date": "2027-05-01",  # After Apr 15
        }
        alert = evaluate_haor_alert(plan)
        assert alert is None

    def test_non_haor_district_no_alert(self):
        """Dhaka Boro rice → no Haor alert (not in haor district list)."""
        plan = {
            "crop": "Rice",
            "season": "Boro",
            "district": "Dhaka",
            "expected_harvest_date": "2027-04-10",
        }
        alert = evaluate_haor_alert(plan)
        assert alert is None

    def test_no_crop_plan_no_alert(self):
        """No crop plan → no alert."""
        alert = evaluate_haor_alert(None)
        assert alert is None

    def test_non_boro_season_no_alert(self):
        """Rice Aman in Sylhet → no alert (wrong season)."""
        plan = {
            "crop": "Rice",
            "season": "Aman",
            "district": "Sylhet",
            "expected_harvest_date": "2027-04-10",
        }
        alert = evaluate_haor_alert(plan)
        assert alert is None

    def test_wrong_crop_no_alert(self):
        """Wheat in Sylhet → no alert (wrong crop)."""
        plan = {
            "crop": "Wheat",
            "season": "Rabi",
            "district": "Sylhet",
            "expected_harvest_date": "2027-04-10",
        }
        alert = evaluate_haor_alert(plan)
        assert alert is None

    def test_no_expected_harvest_date_no_alert(self):
        """Crop plan without expected_harvest_date → no alert."""
        plan = {
            "crop": "Rice",
            "season": "Boro",
            "district": "Sylhet",
        }
        alert = evaluate_haor_alert(plan)
        assert alert is None

    def test_forecast_no_escalation_when_threshold_null(self):
        """Forecast with heavy rain doesn't escalate when threshold is null."""
        plan = {
            "crop": "Rice",
            "season": "Boro",
            "district": "Sylhet",
            "expected_harvest_date": "2027-04-10",
        }
        forecast = {
            "daily": [
                {"precipitation_mm": 50.0},  # Very high rain
            ],
        }
        alert = evaluate_haor_alert(plan, forecast=forecast)
        assert alert is not None
        assert alert.level == "high"  # Already high, no further escalation possible

    def test_all_haor_districts_checked(self):
        """All 6 Haor districts trigger the alert for Boro rice inside window."""
        for district in _HAOR_DISTRICTS:
            plan = {
                "crop": "Rice",
                "season": "Boro",
                "district": district,
                "expected_harvest_date": "2027-04-05",
            }
            alert = evaluate_haor_alert(plan)
            assert alert is not None, f"Expected alert for {district}"
            assert alert.level == "high"

    def test_verified_flag_false(self):
        """All alerts have verified=false until DAE confirmation."""
        plan = {
            "crop": "Rice",
            "season": "Boro",
            "district": "Sylhet",
            "expected_harvest_date": "2027-04-10",
        }
        alert = evaluate_haor_alert(plan)
        assert alert is not None
        assert alert.verified is False

    def test_source_doc_present(self):
        """Alert includes source_doc referencing rulebook/rules.yaml."""
        plan = {
            "crop": "Rice",
            "season": "Boro",
            "district": "Sylhet",
            "expected_harvest_date": "2027-04-10",
        }
        alert = evaluate_haor_alert(plan)
        assert alert is not None
        assert alert.source_doc is not None
        assert "rules.yaml" in alert.source_doc or "risk_service.py" in alert.source_doc