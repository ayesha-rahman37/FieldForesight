# audit_summary

Findings: 64 total. See audit_hardcoded.csv for full rows.

## Counts

- Per category: {'A': 20, 'B': 14, 'C': 9, 'D': 13, 'E': 8}
- Per trigger: {'partly live': 23, 'live': 10, 'live when DB rows exist': 1, 'static (no weather/crop condition)': 1, 'static per risk level': 1, 'static (language branch only)': 1, 'static': 5, 'static (also when data unavailable)': 1, 'static per variety': 2, 'static per crop': 1, 'static per variety string': 1, 'static per cropping_type': 1, 'static series; live only via crop choice': 1, 'static per district': 1, 'static formula': 1, 'static (clock live, satellite claim not)': 1, 'static (shown also for fallback model)': 1, 'static (no seed-vigor input exists)': 1, 'live (same fields)': 1, 'static marketing text': 1, 'static claim over DB historical_yields': 1, 'static label over cache/default value': 1, 'static seed (no TTL refresh in these paths)': 1, 'static fallback shown as real': 1, 'static defaults': 1, 'static shared across districts': 1, 'static shared all crops/districts': 1, 'live if script run manually': 1}
- Per risk: {'medium': 25, 'high': 25, 'low': 14}

## Top 15 highest-risk findings

1. **A06** (A) — NDVI<0.32 alert: thin canopy/pest risk; advice inspect leaves + zinc/sulfur [app/services/risk_service.py:235] shown: Dashboard Field Risks card; risk score +20; trigger: partly live: seeded NDVICache value; source: none
2. **A11** (A) — Default pest alert (weather-claim text) - now behind RISK_ENABLE_DEFAULT_PEST_ALERT default OFF; code retained [app/services/risk_service.py:350] shown: Dashboard Field Risks card (only if flag on); trigger: static (no weather/crop condition); source: none
3. **A12** (A) — Fallback advisory templates by risk_level (high/medium/low): advisory_text + precaution, crop/region/variety i [app/services/groq_service.py:539] shown: AdvisoryRisksCard main text + yellow line; trigger: partly live: risk_level + simulated adj; advice static per level; source: docstring claims modelled on DAE/BRRI/BARI (not in farmer text)
4. **A13** (A) — Fallback climate clauses + overrides: drought/flood/heat texts incl. 'top-dress pause', '10g/L potassium nitra [app/services/groq_service.py:558] shown: AdvisoryRisksCard action items + yellow line; trigger: partly live: simulation % only; source: none
5. **A14** (A) — Medium-risk dose: urea 300g + MOP 200g per decimal; high-risk: last urea/potash installment + 3-4cm standing w [app/services/groq_service.py:586] shown: AdvisoryRisksCard checklist; trigger: static per risk level; source: none
6. **A15** (A) — Free-form LLM advisory text (Groq/Gemini) from prompt facts; no per-item source_doc [app/services/groq_service.py:337] shown: AdvisoryRisksCard advisory text; trigger: partly live: prompt facts (yield/risk/sliders); source: none per item
7. **A20** (A) — Explainability summary sentence (rain/temp/NDVI/variety) + LLM variant summary_text_bn [app/services/explainability_service.py:189] shown: Vegetation & Driver card text; trigger: partly live: region historical averages + cache NDVI; source: none
8. **B02** (B) — risk_thresholds seed: Rice predicted_yield_min 4.5/3.5/3.0 t/ha [app/scripts/seed_samir_data.py:14] shown: Yield alerts + risk level (DB-driven); trigger: live: compared to forecast; source: none ('Standard baseline' description only)
9. **B06** (B) — Risk score: base 25, points +45/+25/+15/+20/+20/+15, news +15/+5, clamp 5-98, levels >=65 high / >=40 medium [app/services/risk_service.py:70] shown: AdvisoryRisksCard 'RISK {score}%' pill; trigger: partly live: components partly live/static; source: none
10. **B08** (B) — Fallback thresholds: rainfall ±20%, temp ±1.5°C; doses 2-3 inch water, 10g/L KNO3 [app/services/groq_service.py:562] shown: Advisory checklist/yellow line; trigger: partly live: simulation only; source: none
11. **C01** (C) — Variety coefficients 0.82-1.18 (HYV 1.0, HYBRID 1.12, BRRI_DHAN_89 1.18...) [app/services/adjustment_rules.py:8] shown: Predicted yield adjustment (all forecasts); trigger: static per variety string; source: comment 'calibrated against field trials' (no doc)
12. **C04** (C) — National yield series 2015-2024 for 7 crops (fallback trend model) [app/services/regional_fallback.py:14] shown: Fallback predicted yield when Prophet model missing/fails; trigger: static series; live only via crop choice; source: comment 'Source-based' - no per-value source_doc
13. **C05** (C) — Regional factors: explicit 4 (Rice/Dhaka 4.1/3.3...) + lat/lon formula (lat-23.8)*0.015, (lon-90)*-0.01 clamp  [app/services/regional_fallback.py:103] shown: Fallback predicted yield; trigger: static per district; source: none for formula districts
14. **C07** (C) — Driver % formula: rain/10, temp/35, ndvi (default 0.5), normalized to 100% [app/services/explainability_service.py:130] shown: Vegetation & Driver card percentages; trigger: partly live: historical averages + cache NDVI; source: none
15. **C08** (C) — Frontend driver reweighting: rainfall*(1+|adj|/60), temp*(1+|adj|/6), min 5; defaults 34.6/16.9/48.5 [frontend/src/features/forecast/VegetationDriverCard.tsx:125] shown: Driver percentages shown; trigger: partly live: slider reweighting of backend/default values; source: none

## Item 3 — already gated / loaded with source (good examples)

- **B13/D13:** docs/rule-config.md + Neo4j :Rule — every rule carries source_doc, verified=false, null=disabled (7/15 decision rules disabled: fertilizer x2, irrigation, spraying, 2 disease, harvest-before-rain). Today's Actions via app/data/action_rules.json + graphdb-first loader.
- **B14:** app/data/haor_flood_rules.json — per-key source_doc + verified=false; null caution/rain values skipped.
- **A11:** default pest alert now behind RISK_ENABLE_DEFAULT_PEST_ALERT (default OFF) — code retained.
- **D06/D07/D13:** advisory provenance badges driven by runtime source/provider/verified fields; 'AI (groq)' only when LLM produced text. Verified is false in practice, so 'BARC Expert Rule' never displays.
- **D12:** weather 'open-meteo' label backed by a real Open-Meteo fetch (Asia/Dhaka timezone, DB cache TTL).
- **B11:** crop_season_config.json explicitly states 'TO BE VERIFIED... Not authoritative' — honest note, but months still unsourced.
- **B12:** docs/knowledge/*.md carry per-file source frontmatter (BRRI/BARI/BJRI/DAE) and feed RAG with source metadata; no verified flag.
- NDVI young-plan gate (previous change): NDVI excluded from risk when days_since_sowing < NDVI_MIN_DAYS_SINCE_SOWING (default 30).

## Item 4 — rules applying to every crop/district with only the title changed

- A12/A13/A14 fallback advisory: 3 risk-level templates, crop/region/variety/dose values interpolated; same action items for every crop.
- A11 default pest alert: per-crop title map, identical description/action for all crops (now gated off).
- A04/A05 salinity & drought alerts: identical text for all crops in listed regions.
- A03 uncertainty, A07-A09 simulation alerts: template text with numbers interpolated.
- A16 safety guardrail: same supplemental warning appended regardless of crop chemical.

## Item 5 — text claims the code does not check

- A11 (historical): weather-change pest claim with no weather input (now gated off).
- D01/D02/D08/D09/D11: Sentinel-2/MODIS 'live/synced' labels while dashboard NDVI reads seeded NDVICache (E01) or frontend default 0.26 (E02); live Sentinel Hub fetch (E08) is not wired to dashboard paths.
- D03 HIGH RELIABILITY: unconditional, shown also for fallback-model predictions (no trained-model check in component).
- D04 'certified seed vigor': no seed-vigor input exists in the prediction path.
- D05 'Calibrated on prediction output': static line, no calibration check at runtime.
- A20/E04 explainability summary presents historical-average/placeholder rain+temp as regional observations; driver % are normalized placeholders (C07/C08), not model attribution.
- A06 NDVI alert claims 'satellite imagery detects...' from seeded cache values (E01), not a fresh fetch.
- Prediction fallback message claims 'documented regional calibration' (C04/C05) for a lat/lon formula + undocumented national series.
- A19 empty-alerts text claims 'Crop conditions are optimal' when alerts list is empty, including when data is unavailable.

## Item 6 — risk_thresholds table rows (source for every row: none recorded; table has no source/verified columns)

Seeded by app/scripts/seed_samir_data.py DEFAULT_THRESHOLDS; descriptions say 'Standard baseline' with no document. Verified flag: none exists.

| crop | region | metric | low | medium | high | unit |
|---|---|---|---|---|---|---|
| Rice | All | predicted_yield_min | 4.5 | 3.5 | 3.0 | ton/ha |
| Rice | All | lower_bound_deficit_pct | 5 | 15 | 25 | % |
| Wheat | All | predicted_yield_min | 3.2 | 2.4 | 1.8 | ton/ha |
| Potato | All | predicted_yield_min | 22 | 18 | 14 | ton/ha |
| Maize | All | predicted_yield_min | 8 | 6.5 | 5 | ton/ha |
| Mustard | All | predicted_yield_min | 1.6 | 1.2 | 0.9 | ton/ha |
| Jute | All | predicted_yield_min | 2.8 | 2.2 | 1.6 | ton/ha |
| Lentil | All | predicted_yield_min | 1.3 | 1.0 | 0.75 | ton/ha |
| All | All | ndvi_vegetation_index | 0.55 | 0.38 | 0.25 | index |

Note: risk_service uses predicted_yield_min thresholds (DB row if present, else code defaults 4.2/3.4/2.8 — B01/A01/A02). The NDVI threshold row is not used by risk_service (hardcoded 0.32, B03). The deficit_pct row's runtime usage was not found in risk_service (only uncertainty band 18% hardcoded, B04).

## Not inspected / limitations

- DB contents beyond counts/rows queried (risk_thresholds full dump, ndvi_cache aggregates, crop_varieties sample, advisory_history pest-text count=52, agri_alerts=0 rows): row-level audit of every historical_yield/variety row was sampled, not exhaustive.
- Built frontend bundle (frontend/dist) and venv/site-packages excluded; node_modules excluded.
- .env not read (per instructions); secret values not printed. Demo credentials in seed script flagged without values (E07).
- docs/knowledge dose-level audit summarized as B12 (file-level), not per-line rows for all 7 files.
- LLM-generated runtime text (Groq/Gemini/chat) cannot be enumerated statically; recorded as A15/A18 classes.
- Neo4j Treatment chemical_rule text returned with encoding '?', recorded via graph_service.py seed source instead (see CSV B09 adjacency/graph findings in summary item 3 context).
