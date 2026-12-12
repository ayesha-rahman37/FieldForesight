# Cross-check diff — PDF parse vs rules.yaml
Rulebook sha256: 4a9c00137a6126ae6d02533744c29eda6088ef6734cb28bf16ae52c51e1402f4
Rules: 137
Source PDF: rule-config-2.pdf (updated, 39 pages; Phase 1+2 + Issues 1-3 + section K follow-up)
Companion data: app/data/bbs_district_season_yield_baseline.csv (555 rows, K-B1)

Automated comparison of the updated PDF text against rules.yaml:
- Rule ids in PDF: 137; in YAML: 137; id sets identical (section K adds
  K-B1..B5, K-V1..V8, K-S1..S11).
- BBS CSV verified against K-B2/K-B5 claims: 555 rows; rice x3/wheat/
  potato/mustard/maize-Rabi 64 each, lentil 62, maize Kharif 45; 3 rows
  n_years=1 (all maize Kharif); 5 wheat rows median=0; no jute rows.
- Number sets per rule (condition+advice, URLs excluded): no YAML numbers
  missing from the PDF; PDF-side extras are only rule-id suffixes and
  source URL/page numbers.
- BN/EN advice-number mismatches (report-only, validator): G-Y1, J-S4
  (inherent to the PDF text; allowlisted in tests/test_rulebook.py).

Manual-condition / parse problems: none
Number-set mismatches PDF-vs-YAML: 0 (condition/advice numbers)
