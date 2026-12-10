"""Section K follow-ups: BBS baseline (K-B), VCI spec (K-V), stage anchors (K-S)."""

import csv
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import baseline_service, rulebook_service, vci_service
from app.services.risk_service import calculate_risk_and_alerts

REPO = Path(__file__).resolve().parents[1]
_CANDIDATES = [
    REPO / "app/data/bbs_district_season_yield_baseline.csv",
    Path("/app/app/data/bbs_district_season_yield_baseline.csv"),
    Path.cwd() / "app/data/bbs_district_season_yield_baseline.csv",
]


def _csv_path():
    return next(p for p in _CANDIDATES if p.exists())


# ---------------------------------------------------------------------------
# K-B: BBS baseline file integrity + lookup semantics
# ---------------------------------------------------------------------------

def test_bbs_csv_matches_pdf_kb_claims():
    rows = list(csv.DictReader(_csv_path().open(encoding="utf-8")))
    assert len(rows) == 555
    counts = {}
    for r in rows:
        counts[(r["crop"], r["season"])] = counts.get((r["crop"], r["season"]), 0) + 1
    assert counts[("rice", "Aus")] == 64 and counts[("rice", "Aman")] == 64 and counts[("rice", "Boro")] == 64
    assert counts[("wheat", "Rabi")] == 64 and counts[("potato", "Rabi")] == 64
    assert counts[("mustard", "Rabi")] == 64 and counts[("maize", "Rabi")] == 64
    assert counts[("lentil", "Rabi")] == 62 and counts[("maize", "Kharif")] == 45
    assert not any(r["crop"] == "jute" for r in rows)  # K-B4
    n1 = [(r["district"], r["crop"], r["season"]) for r in rows if r["n_years"] == "1"]
    assert len(n1) == 3 and all(c == "maize" and s == "Kharif" for _, c, s in n1)  # K-B5
    med0 = [r for r in rows if float(r["baseline_median_t_ha"]) == 0]
    assert len(med0) == 5 and all(r["crop"] == "wheat" for r in med0)  # K-B5


def test_baseline_exact_match_only_and_never_borrowed():
    b = baseline_service.get_baseline("Dhaka", "Rice", "Boro")
    assert b and b["median_t_ha"] > 0 and b["district"] == "Dhaka"
    assert baseline_service.get_baseline("Dhaka", "rice", "boro") is not None  # case-insensitive exact
    assert baseline_service.get_baseline("Dhaka", "rice", None) is None        # season required (K-B2)
    assert baseline_service.get_baseline("Dhaka", "jute", "Kharif") is None    # K-B4
    assert baseline_service.get_baseline("Nowhere", "rice", "Boro") is None


def test_baseline_flags_n1_and_median_zero():
    n1 = baseline_service.get_baseline("Bagerhat", "maize", "Kharif")
    assert n1["low_confidence"] is True and "K-B5" in n1["rule_ids"]
    zero = baseline_service.get_baseline("Bandarban", "wheat", "Rabi")
    assert zero["median_t_ha"] == 0 and zero["usable_for_deficit_pct"] is False  # K-B5
    assert baseline_service.deficit_pct(2.0, zero) is None


def test_deficit_pct_calculation():
    b = baseline_service.get_baseline("Dhaka", "rice", "Boro")
    expected = round((b["median_t_ha"] - 2.0) / b["median_t_ha"] * 100, 2)
    assert baseline_service.deficit_pct(2.0, b) == expected
    assert baseline_service.deficit_pct(2.0, None) is None
    assert baseline_service.deficit_pct(0, b) is None


class _FakeQuery:
    def __init__(self, first_value=None, all_value=None):
        self._first, self._all = first_value, (all_value or [])
    def filter(self, *a, **k): return self
    def order_by(self, *a, **k): return self
    def limit(self, *a, **k): return self
    def first(self): return self._first
    def all(self): return self._all


class _FakeDB:
    def query(self, model):
        if getattr(model, "__name__", "") == "RiskThreshold":
            row = SimpleNamespace(low_threshold=4.2, medium_threshold=3.4, high_threshold=2.8)
            return _FakeQuery(first_value=row)
        return _FakeQuery(first_value=None, all_value=[])


def test_risk_return_includes_bbs_baseline_context_only():
    res = calculate_risk_and_alerts(
        crop="Rice", region="Dhaka", variety_code="HYV",
        predicted_yield=2.0, lower_bound=1.9, upper_bound=2.1,
        db=_FakeDB(), season="Boro",
    )
    ctx = res["yield_baseline"]
    assert ctx["baseline"] is not None and ctx["baseline"]["median_t_ha"] > 0
    assert ctx["deficit_pct"] is not None and ctx["source_doc"]
    # Alert still comes from the DB threshold row, baseline rides along.
    alert = next(a for a in res["alerts"] if a["id"] == "alert-yield-critical")
    assert alert["trigger_inputs"]["bbs_baseline_median_t_ha"] == ctx["baseline"]["median_t_ha"]
    # Without a season there is no baseline and no borrowed substitute (K-B2).
    res2 = calculate_risk_and_alerts(
        crop="Rice", region="Dhaka", variety_code="HYV",
        predicted_yield=2.0, lower_bound=1.9, upper_bound=2.1, db=_FakeDB(),
    )
    assert res2["yield_baseline"]["baseline"] is None
    assert res2["yield_baseline"]["deficit_pct"] is None


# ---------------------------------------------------------------------------
# K-V: VCI spec functions (pipeline itself has not run — spec only)
# ---------------------------------------------------------------------------

def test_vci_config_records_the_spec():
    cfg = vci_service.load_vci_config()
    assert cfg["status"] == "spec_only_not_run"
    assert cfg["source_series"]["product"] == "MOD13Q1.061"
    assert cfg["source_series"]["ndvi_scale_factor"] == 0.0001
    assert cfg["baseline"]["years"] == [2001, 2020]
    assert cfg["cropland_mask"]["igbp_crop_class"] == 12


def test_vci_scale_qa_and_formula():
    assert vci_service.scale_ndvi(5000, True) == pytest.approx(0.5)
    assert vci_service.scale_ndvi(5000, False) is None  # QA masking (K-V1)
    assert vci_service.compute_vci(0.5, 0.2, 0.8) == pytest.approx(50.0)
    assert vci_service.compute_vci(0.8, 0.2, 0.8) == pytest.approx(100.0)
    assert vci_service.compute_vci(0.2, 0.2, 0.8) == pytest.approx(0.0)
    assert vci_service.compute_vci(0.5, 0.8, 0.8) is None   # max <= min: no division
    assert vci_service.compute_vci(None, 0.2, 0.8) is None


def test_vci_class_boundaries():
    assert vci_service.classify_vci(9.9) == "extreme"
    assert vci_service.classify_vci(10) == "severe"
    assert vci_service.classify_vci(20) == "moderate"
    assert vci_service.classify_vci(30) == "mild"
    assert vci_service.classify_vci(40) == "none"
    assert vci_service.classify_vci(None) is None


def test_vci_district_summary_shows_median_and_shares():
    out = vci_service.district_vci_summary([5, 15, 25, 35, 45, None])
    assert out["median_vci"] == pytest.approx(25.0)
    assert out["n_valid"] == 5 and out["n_missing"] == 1
    for label in ("extreme", "severe", "moderate", "mild", "none"):
        assert out["class_shares_pct"][label] == pytest.approx(20.0)
    assert out["status"] == "spec_only_not_run"


# ---------------------------------------------------------------------------
# K-S: anchors (labelled; generic DAT windows stay null)
# ---------------------------------------------------------------------------

def test_rice_anchors_dat_vs_das_never_converted():
    dat = rulebook_service.anchor_at("rice", 15, unit="dat")
    assert any(a["source"] == "K-S1" and a["kind"] == "anchor" for a in dat)
    das = rulebook_service.anchor_at("rice", 80, unit="das", season="Aman")
    assert any(a["source"] == "K-S4" for a in das)
    # 80 DAT must NOT match the DAS-based Aman PI anchor (K-S4).
    not_dat = rulebook_service.anchor_at("rice", 80, unit="dat", season="Aman")
    assert not any(a["source"] == "K-S4" for a in not_dat)


def test_lentil_both_flowering_figures_visible():
    win = rulebook_service.stage_at("Lentil", "Rabi", 47)
    assert win == "flowering"  # J-S4 window 45-50 DAS (kept)
    anchors = rulebook_service.anchor_at("lentil", 48)
    assert any(a["source"] == "K-S7" for a in anchors)  # 46-55 DAS anchor kept separate


def test_jute_anchors_and_no_grainfilling_anchor():
    fl = rulebook_service.anchor_at("jute", 145)
    assert any(a["source"] == "K-S10" and a["stage_id"] == "flowering" for a in fl)
    # K-S6: rice grain-filling/dough split stays null — no anchor there.
    assert rulebook_service.anchor_at("rice", 90, unit="das", season="Boro") == []
    # Anchors never become generic windows via stage_at (K-S11/J-S2).
    assert rulebook_service.stage_at("Rice", "Boro", 90) is None
