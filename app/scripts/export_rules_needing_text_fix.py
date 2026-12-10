#!/usr/bin/env python3
"""Export enabled Today's Actions rules for officer review.

Writes docs/rules_needing_text_fix.csv with one row per ENABLED
decision rule: trigger, advice, source, stage-timing judgement fields
(stage_timing_source / stage_timing_note), and whether the advice text
itself needs a human rewrite (condition-only / observation-only verbs).

Nothing is rewritten here — flagged texts must be rewritten by a
person from the source document.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.services.daily_actions_service import (  # noqa: E402
    _refs_for,
    action_section,
    advice_needs_text_fix,
    get_rule_meta,
    load_action_rules,
    rule_disabled_global,
    trigger_description,
)


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    out_path = repo_root / "docs" / "rules_needing_text_fix.csv"
    meta, meta_source = get_rule_meta()
    rules = load_action_rules()

    rows = []
    for rule in rules:
        if rule_disabled_global(rule, meta):
            continue
        refs = _refs_for(rule, None)
        source_parts = []
        for ref in refs:
            ref_meta = meta.get(ref, {})
            label = f"Rule {ref}"
            if ref_meta.get("source_name"):
                label += f" ({ref_meta['source_name']})"
            if ref_meta.get("source_url"):
                label += f" {ref_meta['source_url']}"
            source_parts.append(label)
        reason = advice_needs_text_fix(rule.get("advice_en") or "")
        rows.append(
            {
                "rule_id": rule["id"],
                "category": rule.get("category") or "",
                "section": action_section(rule),
                "graph_rule_refs": ";".join(refs),
                "trigger": trigger_description(rule),
                "advice_en": rule.get("advice_en") or "",
                "source_doc": "; ".join(source_parts),
                "stage_timing_source": rule.get("stage_timing_source") or "",
                "stage_timing_note": rule.get("stage_timing_note") or "",
                "needs_text_fix": "true" if reason else "false",
                "reason": reason or "",
            }
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(
            fh,
            fieldnames=[
                "rule_id", "category", "section", "graph_rule_refs", "trigger",
                "advice_en", "source_doc", "stage_timing_source",
                "stage_timing_note", "needs_text_fix", "reason",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} enabled rows to {out_path} (rule meta source: {meta_source})")
    for row in rows:
        print(
            f"  {row['rule_id']}\tsection={row['section']}\t"
            f"needs_text_fix={row['needs_text_fix']}\ttrigger={row['trigger']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
