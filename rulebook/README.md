# FieldForesight rulebook

Single source of truth for every agronomic rule in this project.

- `rules.yaml` — all 137 rules transcribed from the updated
  `rule-config-2.pdf` (Phase 1 + Phase 2 + Issues 1-3 + section K
  follow-up: BBS baseline, VCI spec, stage anchors).
  Content is authoritative: numbers, texts,
  sources and flags are preserved exactly as in the PDF. Missing
  values stay `null` with the rule disabled; conflicts stay flagged.
- `schema.json` — JSON Schema for one rule object.
- `validate_rulebook.py` — structural validator, run at app startup
  (`app/main.py` lifespan) and in CI: `python -m rulebook.validate_rulebook`.
  Structural errors block startup. Bangla/English advice number
  mismatches are **reported, never auto-fixed**.
- `crosscheck_diff.md` — automated PDF-vs-YAML number/flag comparison
  generated at transcription time; review it by hand.
- `VERSION` — sha256 of `rules.yaml` (rulebook version hash).

## Editing rules

1. Only change rules in reviewed commits. Never change numbers,
   texts or sources silently — a PDF/DAE/BRRI/BARI/BARC document is
   the authority, and `crosscheck_diff.md` must be regenerated and
   reviewed when the source PDF changes.
2. Verification workflow: a team reviewer checks a rule against its
   source document, then a reviewed commit sets `verified: true`
   together with `verified_by` and `verified_at`. No code path may
   set `verified`. (No external officer approval is required.)
3. Canonical stage vocabulary lives in `stages.yaml` (ids + DAS
   windows from the D-C rules; unknown windows stay absent/null).
   `stage_ids` in rules.yaml stays `null` where the PDF wording does
   not map unambiguously; the service derives effective stage ids
   from `stage_text` keywords for matching. `stage_text` keeps the
   PDF's original wording.
4. Machine `condition` exists only for numeric, fully specified
   triggers (fixed variable registry; no eval). Qualitative rules
   carry `trigger_type: qualitative` and no machine condition.
   Region-keyed C-T7 uses `scope_regions`; variety-keyed rules
   (G-S2, G-W1) use `scope_variety`.

## Consumer access

Only `app/services/rulebook_service.py` reads `rules.yaml`
(enforced by `tests/test_rulebook_guards.py`). Neo4j content is
derived from this file by `scripts/seed_graph.py`; the graph stores
rule ids/relations only. Canonical stage vocabulary and DAS
windows live in `stages.yaml` (from the D-C rules).

## Decisions section

`rules.yaml` also carries a top-level `decisions` list (the former
`app/data/action_rules.json`, merged here so this file is the single
source): Today's Actions decision rules referencing rulebook ids.
The validator checks every decision reference resolves to a rule id.

## Known transcription limits

- `crosscheck_diff.md` was regenerated against the updated PDF:
  id sets identical (137), 0 condition/advice number mismatches.
  The BBS baseline CSV lives at `app/data/bbs_district_season_yield_baseline.csv`
  and is read via `app/services/baseline_service.py` (exact district+
  crop+season only, K-B2). VCI is spec-implemented in
  `app/services/vci_service.py` + `app/data/vci_config.json`; the MODIS
  pipeline has not run, so NDVI stays informational-only. Section-K
  stage anchors live in `stages.yaml` (`anchors:`) and never become
  generic DAT windows (K-S11).
  Two BN/EN advice-number mismatches are inherent to the PDF text
  (G-Y1, J-S4) and are reported, never auto-fixed.
- The PDF was extracted with `pdftotext -layout`. Column-wrap word
  splits were mechanically repaired with a reviewed join-pair list
  (numbers/flags cross-checked per rule id in
  `crosscheck_diff.md`: 0 mismatches). Any remaining spacing
  cosmetics should be fixed against the source document during
  officer review, not guessed here.
