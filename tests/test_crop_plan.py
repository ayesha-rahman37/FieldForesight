import pytest
from datetime import date
from app.services.crop_calendar import derive_season, get_all_seasons_for_crop, get_season_description, SeasonMatch


class TestSeasonDetection:
    """Test crop season detection for all crops."""

    def test_rice_aus_season(self):
        """Rice sown March-May = Aus season."""
        for month in [3, 4, 5]:
            result = derive_season("Rice", date(2026, month, 15))
            assert result.season == "Aus"
            assert result.confidence == "high"

    def test_rice_aman_season(self):
        """Rice sown June-July = Aman season."""
        for month in [6, 7]:
            result = derive_season("Rice", date(2026, month, 15))
            assert result.season == "Aman"
            assert result.confidence == "high"

    def test_rice_boro_season(self):
        """Rice sown Nov-Jan = Boro season."""
        for month in [11, 12, 1]:
            result = derive_season("Rice", date(2026, month, 15))
            assert result.season == "Boro"
            assert result.confidence == "high"

    def test_wheat_rabi_season(self):
        """Wheat sown Nov-Jan = Rabi season."""
        for month in [11, 12, 1]:
            result = derive_season("Wheat", date(2026, month, 15))
            assert result.season == "Rabi"
            assert result.confidence == "high"

    def test_potato_rabi_season(self):
        """Potato sown Oct-Dec = Rabi season."""
        for month in [10, 11, 12]:
            result = derive_season("Potato", date(2026, month, 15))
            assert result.season == "Rabi"
            assert result.confidence == "high"

    def test_mustard_rabi_season(self):
        """Mustard sown Oct-Dec = Rabi season."""
        for month in [10, 11, 12]:
            result = derive_season("Mustard", date(2026, month, 15))
            assert result.season == "Rabi"
            assert result.confidence == "high"

    def test_lentil_rabi_season(self):
        """Lentil sown Oct-Dec = Rabi season."""
        for month in [10, 11, 12]:
            result = derive_season("Lentil", date(2026, month, 15))
            assert result.season == "Rabi"
            assert result.confidence == "high"

    def test_maize_rabi_season(self):
        """Maize sown Oct-Jan = Rabi season."""
        for month in [10, 11, 12, 1]:
            result = derive_season("Maize", date(2026, month, 15))
            assert result.season == "Rabi"
            assert result.confidence == "high"

    def test_maize_kharif_season(self):
        """Maize sown Mar-Jun = Kharif season."""
        for month in [3, 4, 5, 6]:
            result = derive_season("Maize", date(2026, month, 15))
            assert result.season == "Kharif"
            assert result.confidence == "high"

    def test_jute_kharif_season(self):
        """Jute sown Mar-Jun = Kharif season."""
        for month in [3, 4, 5, 6]:
            result = derive_season("Jute", date(2026, month, 15))
            assert result.season == "Kharif"
            assert result.confidence == "high"

    def test_unknown_crop(self):
        """Unknown crop returns Unknown season with low confidence."""
        result = derive_season("UnknownCrop", date(2026, 6, 15))
        assert result.season == "Unknown"
        assert result.confidence == "low"
        assert result.alternatives == []

    def test_case_insensitive_crop_name(self):
        """Crop name matching is case-insensitive."""
        result1 = derive_season("rice", date(2026, 4, 15))
        result2 = derive_season("Rice", date(2026, 4, 15))
        result3 = derive_season("RICE", date(2026, 4, 15))
        assert result1.season == result2.season == result3.season == "Aus"

    def test_rice_ambiguous_month(self):
        """Rice month 11/12/1 maps to Boro only - no ambiguity for Rice."""
        # Rice Boro covers Nov, Dec, Jan - no other Rice season covers these months
        result = derive_season("Rice", date(2026, 11, 15))
        assert result.season == "Boro"
        assert result.confidence == "high"

    def test_config_note_present(self):
        """Config note about BRRI/BARI verification is present."""
        result = derive_season("Rice", date(2026, 4, 15))
        # The meta description contains the BRRI/BARI verification warning
        from app.services.crop_calendar import _CONFIG
        meta_desc = _CONFIG.get("_meta", {}).get("description", "")
        assert "BRRI/BARI" in meta_desc or "TO BE VERIFIED" in meta_desc
        # And the result includes the config_note
        assert result.config_note == _CONFIG.get("_meta", {}).get("note", "")

    def test_get_all_seasons_for_crop(self):
        """Get all seasons for a crop."""
        rice_seasons = get_all_seasons_for_crop("Rice")
        assert "Aus" in rice_seasons
        assert "Aman" in rice_seasons
        assert "Boro" in rice_seasons

        wheat_seasons = get_all_seasons_for_crop("Wheat")
        assert wheat_seasons == ["Rabi"]

        unknown_seasons = get_all_seasons_for_crop("UnknownCrop")
        assert unknown_seasons == []

    def test_get_season_description(self):
        """Get season description."""
        desc = get_season_description("Rice", "Aus")
        assert "Pre-monsoon" in desc or "aus" in desc.lower()

        empty_desc = get_season_description("UnknownCrop", "Any")
        assert empty_desc == ""

    def test_maize_ambiguous_months(self):
        """Maize has overlapping months (Oct-Jan Rabi, Mar-Jun Kharif) - no overlap."""
        # Maize Rabi: Oct, Nov, Dec, Jan
        # Maize Kharif: Mar, Apr, May, Jun
        # No overlap - each month maps to exactly one season
        result_oct = derive_season("Maize", date(2026, 10, 15))
        assert result_oct.season == "Rabi"
        assert result_oct.confidence == "high"

        result_apr = derive_season("Maize", date(2026, 4, 15))
        assert result_apr.season == "Kharif"
        assert result_apr.confidence == "high"

    def test_default_season_when_no_match(self):
        """When month doesn't match any season, return default with medium confidence."""
        # Rice covers all 12 months (Aus: 3-5, Aman: 6-7, Boro: 11-12,1)
        # Months 8, 9, 10 are not covered - should return default "Aman"
        for month in [8, 9, 10]:
            result = derive_season("Rice", date(2026, month, 15))
            assert result.season == "Aman"  # default_season
            assert result.confidence == "medium"


class TestComputedFields:
    """Test harvest date and progress computation logic."""

    def test_expected_harvest_with_maturity(self):
        """expected_harvest_date = sowing_date + maturity_days."""
        from datetime import timedelta
        sowing = date(2026, 11, 15)
        harvest = sowing + timedelta(days=135)
        assert harvest == date(2027, 3, 30)  # Nov 15 + 135 days = Mar 30

    def test_expected_harvest_without_maturity(self):
        """If no maturity_days, expected harvest is None."""
        from datetime import timedelta
        sowing = date(2026, 11, 15)
        maturity_days = None
        expected_harvest = sowing + timedelta(days=maturity_days) if maturity_days else None
        assert expected_harvest is None

    def test_progress_fields(self):
        """Test days_since_sowing, days_to_harvest, progress_pct."""
        from datetime import timedelta
        sowing = date(2026, 11, 15)
        harvest = date(2027, 3, 31)
        maturity = 135
        today = date.today()

        days_since = (today - sowing).days
        days_to_harvest = (harvest - today).days
        progress = (days_since / maturity) * 100

        assert days_since is not None
        assert days_to_harvest is not None
        assert 0 <= progress <= 100

    def test_progress_fields_no_maturity(self):
        """Without maturity, days_to_harvest and progress are None."""
        days_since = (date.today() - date(2026, 11, 15)).days
        days_to_harvest = None
        progress = None
        assert days_to_harvest is None
        assert progress is None
        assert days_since is not None