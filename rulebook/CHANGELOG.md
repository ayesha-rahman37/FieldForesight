# Changelog

## pdf-rule-config-3 (2026-12-10, updated PDF + BBS CSV)

- Transcribed `rule-config-2.pdf` section K: K-B1..B5 (BBS baseline
  file/coverage/qa/jute-null/reliability), K-V1..V8 (VCI computation
  spec + caveats), K-S1..S11 (rice/lentil/jute stage anchors; generic
  windows stay null).
- BBS baseline wired: `app/data/bbs_district_season_yield_baseline.csv`
  (555 rows) + `app/services/baseline_service.py`; risk/advisory
  returns carry `yield_baseline` context (exact match only, n=1
  flagged, median=0 guarded). Deficit-% alert thresholds remain
  null/team-provisional (G-Y1a/G-Y1b); DB thresholds remain the alert
  limits, now with baseline context in trigger_inputs.
- VCI spec implemented as pure functions (`app/services/vci_service.py`,
  `app/data/vci_config.json`): MOD13Q1 scale/QA, 2001-2020 same-pixel
  formula, H-R4 classes, district median + class shares. Pipeline NOT
  run — NDVI remains informational-only, no NDVI alert fires.
- Stage anchors added to `stages.yaml` + `rulebook_service.anchor_at()`
  (labelled anchors; DAS never converted to DAT; K-S6 grain-filling
  split stays null).

## pdf-rule-config-2 (2026-12-10, updated PDF)

- Transcribed updated `rule-config.pdf` (33 pages): 113 rules
  (previous 89 + H-R1..R8 risk-heuristic replacements, 11 section-I
  alert mappings G-Y1a/G-Y1b/G-U1/SAL-1/A-I2m/C-X1m/G-N1/SIM-D/SIM-F/
  SIM-H/PEST-1, J-S1..J-S5 rice/lentil/jute stage windows).
- G-Y1 updated: officer-reserved wording replaced by team-provisional
  wording (source: null, verified: false) per the updated PDF.
- `stages.yaml`: lentil flowering 45-50 DAS (J-S4); rice seedling-age
  classes refined per J-S1; rice intermediate DAT splits stay null
  (J-S2); jute splits stay null (J-S5).
- Risk service aligned to section H/I: fixed yield defaults removed
  (DB thresholds only, team-provisional), invalid fixed NDVI alert
  removed (VCI pending), 18% spread no longer a farmer alert,
  simulation alerts labelled SIMULATION, advisory stores section-I
  rule_ids.
- 2 report-only BN/EN advice-number mismatches inherent to the PDF
  (G-Y1, J-S4); allowlisted in tests, never auto-fixed.


## pdf-rule-config-1 (2026-12-10)

- Initial transcription of `rule-config-1.pdf` (Phase 1 + Phase 2,
  89 rules: A-F1..F11, A-I1..I4, A-S1, A-D1..D11, B-H1..H10, B-S1..S17,
  B-P1..P5, C-X1..X4, C-T1..T10, D-C1..C9, E-V1..V2, G-S1..S3/G-D1/G-W1/G-Y1).
- All rules `verified: false` (no officer verification yet).
- `null` values and disabled flags preserved exactly as in the PDF;
  RESOLVED/conflict notes preserved in `status_notes`/`conflicts`.
- Supersedes the earlier 46-rule `docs/rule-config.md` +
  `app/data/action_rules.json` transcription effort (kept in repo
  until Phase 3 rewiring replaces consumers; not part of this change).
- Follow-up: canonical stage vocabulary + DAS windows from D-C rules
  added as `stages.yaml` (unknown windows null); derived
  segment-level graph crops pruned to the canonical seven;
  risk heuristics explicitly marked internal/provisional
  (`verified: false, source: null`); DB risk_thresholds kept as
  team-set provisional limits. Officer approval no longer required
  for verification workflow or G-Y1 decisions.
- Follow-up: PDF column-wrap word-spacing artifacts mechanically
  repaired (reviewed join pairs only; numbers/flags unchanged,
  verified by cross-check). The 15 decision rules from
  `app/data/action_rules.json` merged into the `decisions` section
  of this file; `docs/rule-config.md` and
  `app/data/action_rules.json` deleted. `daily_actions_service`
  now reads decisions + fallback rule meta from this file.
- Validator + PDF cross-check added (`validate_rulebook.py`,
  `crosscheck_diff.md`): 0 number/flag mismatches at import.
