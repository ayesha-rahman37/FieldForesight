"""Rulebook Phase 1 tests: shipped rules.yaml validates; tampering is caught."""

import copy
from pathlib import Path

import pytest

from rulebook.validate_rulebook import EXPECTED_IDS, load_rules, validate_data, validate_file

def _find_rules_path() -> Path:
    candidates = [
        Path(__file__).resolve().parents[1] / "rulebook" / "rules.yaml",
        Path("/app/rulebook/rules.yaml"),
        Path.cwd() / "rulebook" / "rules.yaml",
    ]
    return next((c for c in candidates if c.exists()), candidates[0])


RULES_PATH = _find_rules_path()


# BN/EN advice-number mismatches inherent to the updated PDF (report-only,
# never auto-fixed): G-Y1 EN cites rule ids H-R2/G-Y1a/G-Y1b (numbers 1/1/2)
# absent from BN; J-S4 EN mentions generic 119 d absent from BN.
KNOWN_BN_EN_MISMATCHES = {"G-Y1", "J-S4"}


def test_shipped_rulebook_validates_clean():
    errors, mismatches = validate_file(RULES_PATH)
    assert errors == []
    mismatch_ids = {m.split(":")[0] for m in mismatches}
    assert mismatch_ids == KNOWN_BN_EN_MISMATCHES


def test_rulebook_has_exactly_the_pdf_id_set():
    rules = load_rules(RULES_PATH)
    ids = [r["id"] for r in rules]
    assert len(ids) == 137
    assert len(set(ids)) == 137
    assert set(ids) == set(EXPECTED_IDS)


def test_duplicate_id_is_an_error():
    rules = copy.deepcopy(load_rules(RULES_PATH))
    rules.append(copy.deepcopy(rules[0]))
    errors, _ = validate_data(rules)
    assert any("duplicate" in e for e in errors)


def test_enabled_rule_with_null_condition_value_is_an_error():
    rules = copy.deepcopy(load_rules(RULES_PATH))
    target = next(r for r in rules if r["id"] == "A-F3")
    target["trigger_type"] = "numeric"
    target["condition"] = {"all": [{"variable": "rain_mm", "op": ">", "value": None, "unit": "mm"}]}
    errors, _ = validate_data(rules)
    assert any("A-F3" in e and "null" in e for e in errors)


def test_verified_true_requires_by_and_at():
    rules = copy.deepcopy(load_rules(RULES_PATH))
    rules[0]["verified"] = True
    errors, _ = validate_data(rules)
    assert any("verified_by" in e for e in errors)


def test_missing_source_name_is_an_error():
    rules = copy.deepcopy(load_rules(RULES_PATH))
    rules[0]["source"]["name"] = ""
    errors, _ = validate_data(rules)
    assert any("source.name is required" in e for e in errors)


def test_bn_en_number_mismatch_is_reported_not_fixed():
    rules = copy.deepcopy(load_rules(RULES_PATH))
    target = next(r for r in rules if r["id"] == "A-F5")
    original_bn = target["advice_bn"]
    target["advice_bn"] = original_bn.replace("১৫০", "৯৯৯") if "১৫০" in original_bn else original_bn + " 999"
    errors, mismatches = validate_data(rules)
    # Reported as mismatch; structural validation itself still passes.
    assert any("A-F5" in m for m in mismatches)
    assert not any("A-F5" in e for e in errors)
    # And the tampered data was not silently rewritten by the validator.
    assert target["advice_bn"] != original_bn
