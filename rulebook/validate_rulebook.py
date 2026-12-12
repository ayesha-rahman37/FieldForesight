"""Rulebook validator.

Run standalone:  python -m rulebook.validate_rulebook
Also run at app startup (app/main.py lifespan) and in CI; structural
errors block startup. Bangla/English advice number mismatches are
REPORTED (printed + returned), never silently fixed.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import yaml

EXPECTED_IDS = [
    "A-F1", "A-F2", "A-F3", "A-F4", "A-F5", "A-F6", "A-F7", "A-F8", "A-F9", "A-F10", "A-F11",
    "A-I1", "A-I2", "A-I3", "A-I4", "A-S1", "A-D1", "A-D2", "A-D3",
    "B-H1", "B-H2", "B-H8", "B-H9", "B-H10", "B-H3", "B-H4", "B-H5", "B-H6", "B-H7",
    "B-S10", "B-S3", "B-S11", "B-S12", "B-S1", "B-S13", "B-S2", "B-S4", "B-S5", "B-S6",
    "B-S7", "B-S14", "B-S9", "B-S16", "B-S17", "B-S8",
    "B-P1", "B-P2", "B-P3", "B-P4", "B-P5",
    "C-X1", "C-X2", "C-X3", "C-X4",
    "C-T1", "C-T2", "C-T3", "C-T4", "C-T5", "C-T6", "C-T7", "C-T8", "C-T9", "C-T10",
    "D-C1", "D-C2", "D-C3", "D-C4", "D-C5", "D-C6", "D-C7", "D-C8", "D-C9",
    "E-V1", "E-V2",
    "A-D4", "A-D5", "A-D6", "A-D7", "A-D8", "A-D9", "A-D10", "A-D11",
    "G-S1", "G-S2", "G-S3", "G-D1", "G-W1", "G-Y1",
    "H-R1", "H-R2", "H-R3", "H-R4", "H-R5", "H-R6", "H-R7", "H-R8",
    "G-Y1a", "G-Y1b", "G-U1", "SAL-1", "A-I2m", "C-X1m", "G-N1",
    "SIM-D", "SIM-F", "SIM-H", "PEST-1",
    "J-S1", "J-S2", "J-S3", "J-S4", "J-S5",
    "K-B1", "K-B2", "K-B3", "K-B4", "K-B5",
    "K-V1", "K-V2", "K-V3", "K-V4", "K-V5", "K-V6", "K-V7", "K-V8",
    "K-S1", "K-S2", "K-S3", "K-S4", "K-S5", "K-S6", "K-S7", "K-S8", "K-S9", "K-S10", "K-S11",
]

DEFAULT_RULES_PATH = Path(__file__).resolve().parent / "rules.yaml"
_BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def _numbers(text: Any) -> List[str]:
    return sorted(re.findall(r"\d+(?:\.\d+)?", str(text or "").translate(_BN_DIGITS)))


def _condition_entries(rule: Dict[str, Any]) -> List[Dict[str, Any]]:
    cond = rule.get("condition") or {}
    entries: List[Dict[str, Any]] = []
    for key in ("all", "any"):
        entries.extend(cond.get(key) or [])
    return entries


def load_rules(path: Path | None = None) -> List[Dict[str, Any]]:
    data = yaml.safe_load(Path(path or DEFAULT_RULES_PATH).read_text(encoding="utf-8"))
    return list((data or {}).get("rules") or [])


def validate_data(rules: List[Dict[str, Any]]) -> Tuple[List[str], List[str]]:
    """Return (errors, bn_en_number_mismatches)."""
    errors: List[str] = []
    mismatches: List[str] = []

    ids = [r.get("id") for r in rules]
    if len(ids) != len(set(ids)):
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        errors.append(f"duplicate rule ids: {dupes}")
    if set(ids) != set(EXPECTED_IDS):
        missing = sorted(set(EXPECTED_IDS) - set(ids))
        extra = sorted(set(ids) - set(EXPECTED_IDS))
        if missing:
            errors.append(f"missing rule ids vs PDF set ({len(EXPECTED_IDS)}): {missing}")
        if extra:
            errors.append(f"unexpected rule ids not in PDF set: {extra}")

    for rule in rules:
        rid = rule.get("id", "<unknown>")
        source = rule.get("source") or {}
        if not str(source.get("name") or "").strip():
            errors.append(f"{rid}: source.name is required")
        if rule.get("verified") is True:
            if not rule.get("verified_by") or not rule.get("verified_at"):
                errors.append(f"{rid}: verified=true requires verified_by and verified_at")
        entries = _condition_entries(rule)
        null_needed = [e for e in entries if e.get("value") is None]
        if rule.get("enabled") and null_needed:
            errors.append(
                f"{rid}: enabled=true but condition has null value(s): "
                f"{[e.get('variable') for e in null_needed]}"
            )
        if rule.get("trigger_type") == "numeric" and not entries and not rule.get("scope_regions"):
            errors.append(f"{rid}: trigger_type=numeric requires a machine condition (or scope_regions)")
        if rule.get("enabled"):
            if not str(rule.get("advice_en") or "").strip():
                errors.append(f"{rid}: enabled rule requires advice_en")
            if not str(rule.get("advice_bn") or "").strip():
                errors.append(f"{rid}: enabled rule requires advice_bn")
        if _numbers(rule.get("advice_en")) != _numbers(rule.get("advice_bn")):
            mismatches.append(
                f"{rid}: advice numbers differ en={_numbers(rule.get('advice_en'))} "
                f"bn={_numbers(rule.get('advice_bn'))}"
            )
    return errors, mismatches


def validate_file(path: Path | None = None) -> Tuple[List[str], List[str]]:
    rules_path = Path(path or DEFAULT_RULES_PATH)
    errors, mismatches = validate_data(load_rules(rules_path))
    data = yaml.safe_load(rules_path.read_text(encoding="utf-8")) or {}
    known_ids = {r.get("id") for r in load_rules(rules_path)}
    for decision in data.get("decisions") or []:
        refs = list(decision.get("rule_refs") or [])
        refs += list((decision.get("rule_refs_by_crop") or {}).values())
        for ref in refs:
            if ref not in known_ids:
                errors.append(f"decision {decision.get('id')}: unknown rule ref {ref}")
    return errors, mismatches


def main(argv: list[str] | None = None) -> int:
    path = Path(argv[1]) if argv and len(argv) > 1 else None
    errors, mismatches = validate_file(path)
    for mismatch in mismatches:
        print(f"BN/EN NUMBER MISMATCH (report only, not auto-fixed): {mismatch}")
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print(f"rulebook OK ({len(EXPECTED_IDS)} rules, {len(mismatches)} bn/en mismatches reported)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
