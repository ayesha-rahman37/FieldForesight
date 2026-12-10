# rule-config

Bangladesh crop weather rules for input decisions, harvest, post-harvest and extreme weather.

Each rule records **crop**, **season**, **growth_stage**, the **condition** (weather or field variable and value), the **advice** text, the **source** name with page or section and URL where available, **enabled**, and **verified: false**. No rule in this file is verified yet: verification waits for a DAE officer or agronomist to check it.

- **enabled: true** — A sourced value or qualitative condition is present. The rule may run, but it is still `verified: false`.
- **null = disabled** — Where a number was not found in BRRI, BARI, BARC or DAE/BAMIS sources, the value is `null` and the rule stays off. A missing rule is better than a wrong number.
- **Conflict = disabled** — Where sources disagree or a dose is ambiguous, the disputed part is disabled and flagged for DAE confirmation.

## Contents

- **A. Input decisions (before harvest)** — fertilizer and rain, urea splits, irrigation and AWD, spraying, disease weather.
- **B. Harvest and post-harvest** — when to harvest, drying, storage moisture, potato lifting and curing.
- **C. Extreme weather** — haor flash-flood window, cold and heat damage limits by growth stage.
- **Conflicts, nulls and sources** — every disabled rule in one list, with source URLs.

Abbreviations: DAE = Department of Agricultural Extension; BAMIS = Bangladesh Agro-Meteorological Information Service; BRRI = Bangladesh Rice Research Institute; BARI = Bangladesh Agricultural Research Institute; BARC = Bangladesh Agricultural Research Council; DAT = days after transplanting; DAS = days after sowing; PI = panicle initiation; AWD = alternate wetting and drying; RH = relative humidity.

> Every rule in this file is `verified: false` until a DAE officer or agronomist checks it. IRRI figures are flagged where used; they are not BRRI figures.

---

## A. Input decisions — fertilizer and rain

The general rain-loss threshold after top-dressing and the advised dry days before and after application were not found in the BRRI, BARI, BARC or DAE sources checked, so those values stay `null`. Urea split timings below are sourced per crop.

| Rule | crop / season / growth_stage | condition (variable + value) | advice | source | enabled / verified |
|---|---|---|---|---|---|
| A-F1 | all crops / all / top-dressing | rainfall after top-dressing causing loss = null mm; dry days before = null; dry days after = null | Do not trigger a rain-loss warning from an invented threshold. | Not found in BRRI / BARI / BARC / DAE sources checked | false / false |
| A-F2 | potato / Rabi / sprouting, basal | rainfall > 22 mm (period unspecified in source) | Postpone fertilizer application. | DAE/BAMIS National Bulletin 06.11.2024 — https://www.bamis.gov.bd/en/bulletin/view/38133/ | false / false (period missing) |
| A-F3 | rice / Boro, long duration >150 d / basal to PI | urea split = thirds: basal at land preparation; tiller stage 20-25 d after 1st dose; 5-7 d before PI | Apply urea in three equal splits at those stages. | BAMIS Boro rice page — https://www.bamis.gov.bd/en/croppnp/1/all/75/ | true / false |
| A-F4 | rice / Boro, short duration <150 d / basal to PI | urea split = thirds: 15-20 DAT; 30-35 DAT; 5-7 d before PI | Apply urea in three equal splits at those stages. | BAMIS Boro rice page — https://www.bamis.gov.bd/en/croppnp/1/all/75/ | true / false |
| A-F5 | wheat / Rabi / basal and three-leaf | basal urea 150-175 kg/ha; top-dress 75-90 kg/ha at three-leaf stage with first irrigation, moist soil | Apply basal at land preparation; top-dress at three-leaf with first irrigation. | BAMIS wheat page — https://www.bamis.gov.bd/en/croppnp/1/all/9/ | true / false |

DAT = days after transplanting. PI = panicle initiation.

### A. Input decisions — urea splits, other crops

For potato and mustard the printed basal and top-dress figures repeat the same range, so it is unclear whether each figure is a separate dose or the total repeated. The dose-total part of those rules is disabled; only the timing is recorded.

| Rule | crop / season / growth_stage | condition (variable + value) | advice | source | enabled / verified |
|---|---|---|---|---|---|
| A-F6 | potato / Rabi / basal and 30-35 DAS | printed urea 160-175 kg/ha at basal and again 160-175 kg/ha at top-dress 30-35 DAS; dose total = null (ambiguous) | Record top-dress timing 30-35 DAS only. Do not sum the two printed figures until DAE confirms. | BAMIS potato guidance (crop page / bulletin) | false / false (dose total) |
| A-F7 | mustard / Rabi / before sowing and before flowering | printed urea 125-150 kg/ha before sowing and again 125-150 kg/ha before flowering; dose total = null (ambiguous) | Record the two timings only. Do not sum the printed figures until DAE confirms. | BAMIS mustard guidance (crop page / bulletin) | false / false (dose total) |
| A-F8 | lentil / Rabi / basal | basal urea only, 40-45 kg/ha; top-dress = none stated | Apply basal urea only. | BAMIS lentil guidance (crop page / bulletin) | true / false |
| A-F9 | maize / Rabi and Kharif-1 / basal to 40-50 d | urea split = thirds: basal; 25-30 d after germination; 40-50 d after germination | Apply urea in three splits at those stages. | BAMIS maize page — https://www.bamis.gov.bd/en/croppnp/1/all/8/ | true / false |

DAS = days after sowing. Ambiguous dose totals stay disabled — see Conflicts and nulls.

### A. Input decisions — irrigation, spraying, disease weather

| Rule | crop / season / growth_stage | condition (variable + value) | advice | source | enabled / verified |
|---|---|---|---|---|---|
| A-I1 | all crops / all / irrigation decision | forecast rainfall to skip or delay irrigation = null mm | No numeric skip rule. Qualitatively, avoid irrigation, fertilizer and pesticide application if heavy rain or cyclone is forecast. | DAE/BAMIS Sitrang advisory (qualitative) | false / false (numeric part) |
| A-I2 | rice / Boro / ~15 DAT to flowering, then flowering to dough | AWD re-irrigation depth: BRRI Knowledge Bank 20 cm below ground; BRRI trial best 15 cm; BAMIS 5-7 cm standing water tillering to panicle. Flowering to dough: 2-4 cm standing water | Conflict flagged. AWD depth rule stays off pending DAE confirmation; do not pick 15 cm or 20 cm silently. | BRRI Rice Knowledge Bank (AWD); Paul et al., Bangladesh Rice Journal 2013, 17(1-2):33-37 — https://www.banglajol.info/index.php/BRJ/article/view/20899 ; BAMIS Boro page — https://www.bamis.gov.bd/en/croppnp/1/all/75/ | false / false (depth conflict) |
| A-S1 | all crops / all / spraying | rain-free hours after spraying = null h; wind speed limit = null | No numeric spray window. Qualitatively, avoid spraying if rain is forecast; spray in fair, cloud-free weather. | DAE/BAMIS advisories (qualitative); no numeric limit found | false / false |
| A-D1 | potato / Rabi / vegetative to tuber bulking | late blight: temperature 16-20 C, cold and humid, fog / dew / drizzle; RH = null %; wet days = null | Warn of late-blight-favourable weather when cold, humid, foggy conditions occur. | BAMIS Crop Weather Calendar of Potato, Bogura region — https://www.bamis.gov.bd/res/public/calendars/2019/11/14/8846.pdf | true / false (qualitative) |
| A-D2 | potato / Rabi / late blight risk period | secondary report: night 10-16 C, day 16-23 C, RH > 90%, fog; epidemic in 2-3 d | Flagged as not primary. Do not enable until the primary BARI/DAE text is checked. | BARI via secondary report (not primary) | false / false |
| A-D3 | rice / Boro and Aman / PI to flowering | neck blast: temperature ~25-28 C, RH > 93%, leaf wetness 7-14 h; wet days = null | Warn of neck-blast-favourable weather at PI to flowering under those conditions. | Rashid et al., PLOS One (BRRI authors) — https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0358537 | true / false |

---

## B. Harvest and post-harvest — when to harvest

| Rule | crop / season / growth_stage | condition (variable + value) | advice | source | enabled / verified |
|---|---|---|---|---|---|
| B-H1 | rice / Boro and Aman / maturity | yellow grains >= 80% per panicle | Harvest, thresh immediately, sun-dry 4-5 days. | BARC Handbook of Agricultural Technology 2013, section 1.4, p.20 — https://www.slideshare.net/slideshow/hand-book-of-agricultural-technology/38485729 | true / false |
| B-H2 | rice / Boro and Aman / maturity | 80-85% straw-coloured grains; grain moisture 20-25%; Boro 28-35 d after heading, Aman 32-38 d after heading | Use as supporting maturity check. Flagged: IRRI, not BRRI. | IRRI Rice Knowledge Bank, Harvesting — http://www.knowledgebank.irri.org/training/fact-sheets/item/harvesting-fact-sheet?tmpl=component&print=1 | true / false |
| B-H3 | wheat / Rabi / full maturity | full maturity on a sunny day; harvest grain moisture = null % | Harvest at full maturity on a sunny day. | BARC Handbook 2013, section 2.4, p.26 (seed drying); BAMIS wheat page — https://www.bamis.gov.bd/en/croppnp/1/all/9/ | true / false (qualitative) |
| B-H4 | mustard / Rabi / maturity | mature plants >= 80% | Harvest after a rain spell has passed; sun-dry the harvest. | BAMIS / BARC mustard guidance | true / false |
| B-H5 | lentil / Rabi / maturity | almost all pods brown | Collect in the morning to reduce shattering. | BAMIS / BARC lentil guidance | true / false (qualitative) |
| B-H6 | maize / Rabi and Kharif-1 / maturity | husk dry and black layer formed; commonly harvested at grain moisture 15-25% | Harvest when husk is dry and black layer has formed. | BARC Handbook 2013, section 3.4, p.34 | true / false |
| B-H7 | jute / Kharif / maturity | 110-120 DAS (low confidence) | Do not enable until a primary source is confirmed. | Low-confidence finding; primary source not confirmed | false / false |

### B. Harvest and post-harvest — drying and storage

Seed moisture and food-grain moisture are kept separate. A seed figure must not be used as the food-grain storage rule.

| Rule | crop / season / growth_stage | condition (variable + value) | advice | source | enabled / verified |
|---|---|---|---|---|---|
| B-S1 | rice grain / Boro and Aman / storage | grain moisture <= 14%; for 8-12 months storage <= 13% | Dry to at most 14%, or 13% for 8-12 months storage. | IRRI Rice Knowledge Bank, Drying — http://www.knowledgebank.irri.org/step-by-step-production/postharvest/drying?tmpl=component-category&print=1 | true / false |
| B-S2 | rice seed / Boro and Aman / seed storage | seed moisture < 12% | Dry seed below 12% before storage. | BARC Handbook 2013, rice section | true / false |
| B-S3 | rice / Boro and Aman / drying | rain during sun-drying | Cover or collect the grain immediately when rain comes. | IRRI Rice Knowledge Bank, Paddy drying systems — http://knowledgebank.irri.org/step-by-step-production/item/paddy-drying-systems | true / false |
| B-S4 | wheat seed / Rabi / seed storage | seed moisture < 12%; food-grain storage moisture = null % | Dry seed below 12%. No food-grain storage figure is set. | BARC Handbook 2013, section 2.4, p.26 | true / false (seed only) |
| B-S5 | maize / Rabi and Kharif-1 / drying and storage | cob sun-drying 2-3 d; storage moisture 12-13% | Sun-dry cobs 2-3 days; store at 12-13% moisture. | BARC Handbook 2013, section 3.4, p.34 | true / false |
| B-S6 | lentil seed / Rabi / seed storage | seed storage moisture 8-9% (seed, not food grain) | Store seed at 8-9% moisture. | BAMIS / BARC lentil guidance | true / false (seed only) |
| B-S7 | mustard / Rabi / drying and storage | drying days = null; storage moisture = null % | Sun-dry after harvest (B-H4); no drying-day or storage figure is set. | Not found in sources checked | false / false |
| B-S8 | jute / Kharif / drying and storage | drying = null; storage moisture = null % | No drying or storage rule is set. | Not found in sources checked | false / false |
| B-S9 | other crops / all / drying | rain-cover advice for non-rice crops = null | Do not copy the rice rain-cover rule to other crops without a source. | Not found in sources checked | false / false |

### B. Harvest and post-harvest — potato lifting and curing

| Rule | crop / season / growth_stage | condition (variable + value) | advice | source | enabled / verified |
|---|---|---|---|---|---|
| B-P1 | potato / Rabi / maturity | 80-90 DAS depending on variety (conflict: another source gives 80-120 DAS); >= 80% plants mature with yellow leaves | Lift when at least 80% of plants are mature; treat the DAS range as variety-dependent. | BAMIS / BARI potato guidance; DAS conflict flagged | true / false (maturity sign) |
| B-P2 | potato / Rabi / lifting | dry, sunny weather for lifting; soil moisture = null % | Lift in dry, sunny conditions. No soil-moisture threshold is set. | BAMIS / BARI potato guidance | true / false (qualitative) |
| B-P3 | potato / Rabi / pre-harvest | stop irrigation 5-7 d before haulm pulling, or 7-10 d before digging with tops removed | Stop irrigation ahead of haulm pulling or digging as stated. | BAMIS / BARI potato guidance | true / false |
| B-P4 | potato / Rabi / curing | tubers under soil 7-10 d after haulm removal; then shade, ventilated, at least 3-5 d after lifting (sequence to confirm) | Cure as stated; confirm the exact sequence with DAE before relying on the order. | BAMIS / BARI potato guidance; sequence flagged | true / false (confirm order) |
| B-P5 | potato / Rabi / cold storage | cold store 2.5-4.0 C, RH 85-95% (printed figures, OCR caution) | Store at 2.5-4.0 C and 85-95% RH; check the printed source before use. | BARI/BARC potato guidance; OCR caution flagged | true / false (check print) |

DAS = days after sowing. The 80-90 vs 80-120 DAS conflict and the curing sequence both need DAE confirmation.

---

## C. Extreme weather — haor flash flood and Boro temperature limits

| Rule | crop / season / growth_stage | condition (variable + value) | advice | source | enabled / verified |
|---|---|---|---|---|---|
| C-X1 | rice / Boro, haor / maturity to harvest | flash-flood risk window 20 Mar-15 Apr; early floods 3rd-4th week of Mar, commonly 1st-2nd week of Apr | Plan haor Boro harvest by end of March where possible. 15 April is not a safe end date. | Hossain et al., Sustainability 2023 (IRRI/BRRI authors) — https://econpapers.repec.org/article/gamjsusta/v_3a15_3ay_3a2023_3ai_3a24_3ap_3a16873-_3ad_3a1300764.htm | true / false |
| C-T1 | rice / Boro / germination to ripening | weekly average daily minimum temperature critical limits: germination <10 C; seedling/transplant <13 C; physiological PI <15 C; agronomic PI <18 C; reduction division (12-14 d before heading) <19 C; flowering <22 C; ripening <18 C | Warn of cold damage risk when the weekly average daily minimum falls below the stage limit. | Kabir et al., Bangladesh Rice Journal 2015, p.21, Table 1 — https://banglajol.info/index.php/BRJ/article/view/28161 | true / false |
| C-T2 | rice / Boro / booting to heading | BAMIS: morning 12-13 C and day 28-29 C for 5-6 d (conflicts with C-T1) | Disabled until the conflict with Kabir et al. is resolved. | BAMIS Boro page — https://www.bamis.gov.bd/en/croppnp/1/all/75/ | false / false (conflict) |
| C-T3 | rice / Boro / flowering | heat >= 35 C for 1-2 h | Warn of heat damage risk at flowering. | BAMIS Boro guidance | true / false |
| C-T4 | rice / Aus and Aman / all stages | cold and heat damage thresholds = null | No Aus or Aman temperature-damage rule is set. | Not found in sources checked | false / false |

### C. Extreme weather — cold and heat limits, other crops

| Rule | crop / season / growth_stage | condition (variable + value) | advice | source | enabled / verified |
|---|---|---|---|---|---|
| C-T5 | wheat / Rabi / flowering to grain formation | maximum temperature > 30 C warning; cold/frost limit = null | Warn when maximum temperature exceeds 30 C at flowering to grain formation. | BAMIS Crop Weather Calendar of Wheat | true / false (heat only) |
| C-T6 | potato / Rabi / tuber formation | temperature > 25 C: tuber formation decreases; 29 C: complete inhibition; frost limit = null | Warn of reduced or stopped tuber formation above those temperatures. | BAMIS potato guidance | true / false (heat only) |
| C-T7 | mustard / Rabi / growth stages | heat threshold conflict: maximum >30 C vs >32 C | Disabled until DAE confirms which threshold applies. | BAMIS mustard guidance; conflict flagged | false / false (conflict) |
| C-T8 | lentil / Rabi / germination, flowering, pod | germination harmful <10 C or >24 C; flowering/pod affected >32 C; cold limit at flowering = null | Warn outside the germination range and above 32 C at flowering/pod stage. | BAMIS lentil guidance | true / false |
| C-T9 | maize / Rabi and Kharif-1 / germination, flowering | germination <10 C harmful; flowering around >=35 C hampers fertilisation | Warn below 10 C at germination and around 35 C or above at flowering. | BAMIS maize page — https://www.bamis.gov.bd/en/croppnp/1/all/8/ | true / false |

---

## Conflicts, nulls and sources

### Disabled rules — keep off until resolved

- **A-F1** general fertilizer rain-loss mm and dry days before/after top-dressing: **null**, not found.
- **A-F2** potato rainfall >22 mm: period unspecified, so the rule cannot be timed.
- **A-F6 / A-F7** potato and mustard urea dose totals: printed basal and top-dress figures repeat; ambiguity unresolved.
- **A-I1** irrigation-skip rainfall mm: **null**; only the qualitative heavy-rain/cyclone advice stands.
- **A-I2** AWD re-irrigation depth: 20 cm (BRRI Knowledge Bank) vs 15 cm best (BRRI trial) vs 5-7 cm standing (BAMIS).
- **A-S1** spraying rain-free hours and wind limit: **null**; qualitative advice only.
- **A-D1 / A-D3** disease wet-days: **null**; **A-D2** late-blight RH figure is secondary, not primary.
- **B-H3** wheat harvest moisture, **B-S4** wheat food-grain storage, **B-S7** mustard drying/storage, **B-S8** jute drying/storage, **B-S9** non-rice rain-cover, **B-P2** potato soil moisture: **null**.
- **B-H7** jute 110-120 DAS: low confidence. **B-P1** potato 80-90 vs 80-120 DAS conflict. **B-P4** curing sequence and **B-P5** cold-store print need checking.
- **C-T2** BAMIS Boro cold figures conflict with Kabir et al.; **C-T4** Aus/Aman thresholds **null**; **C-T7** mustard >30 vs >32 C conflict; wheat and potato frost limits **null**.

### Source URLs

- BAMIS Boro: https://www.bamis.gov.bd/en/croppnp/1/all/75/ — wheat: https://www.bamis.gov.bd/en/croppnp/1/all/9/ — maize: https://www.bamis.gov.bd/en/croppnp/1/all/8/
- DAE/BAMIS National Bulletin 06.11.2024: https://www.bamis.gov.bd/en/bulletin/view/38133/
- BAMIS Potato calendar: https://www.bamis.gov.bd/res/public/calendars/2019/11/14/8846.pdf
- Paul et al. AWD trial: https://www.banglajol.info/index.php/BRJ/article/view/20899 — Kabir et al. cold limits: https://banglajol.info/index.php/BRJ/article/view/28161
- Rashid et al. neck blast: https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0358537
- Hossain et al. haor flash flood: https://econpapers.repec.org/article/gamjsusta/v_3a15_3ay_3a2023_3ai_3a24_3ap_3a16873-_3ad_3a1300764.htm
- BARC Handbook of Agricultural Technology 2013: https://www.slideshare.net/slideshow/hand-book-of-agricultural-technology/38485729
- IRRI Harvesting: http://www.knowledgebank.irri.org/training/fact-sheets/item/harvesting-fact-sheet?tmpl=component&print=1 — Drying: http://www.knowledgebank.irri.org/step-by-step-production/postharvest/drying?tmpl=component-category&print=1 — Paddy drying: http://knowledgebank.irri.org/step-by-step-production/item/paddy-drying-systems

---

Every rule in this file is `verified: false` until a DAE officer or agronomist checks it. IRRI figures are flagged where used; they are not BRRI figures.
