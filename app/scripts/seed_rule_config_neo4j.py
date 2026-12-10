#!/usr/bin/env python3
"""Seed the rule-config (docs/rule-config.md) into Neo4j.

Creates (:Rule) nodes linked from existing (:Crop) nodes:

    (Crop {name})-[:HAS_RULE]->(Rule {rule_id})

Rule properties:
    rule_id, category, crop, season, growth_stage, condition_text,
    advice, source_name, source_url, enabled, verified, flag_note

All rules are verified=false (verification waits for a DAE officer /
agronomist). Rules with null/conflicting values keep enabled=false,
exactly as recorded in docs/rule-config.md — this script does not
invent or change any threshold.

Idempotent: MERGE on rule_id, safe to re-run.
Connection from env: NEO4J_URI (default bolt://localhost:7687),
NEO4J_USER (default neo4j), NEO4J_PASSWORD (required).
"""

from __future__ import annotations

import os
import sys

# (rule_id, category, crop, season, growth_stage, condition, advice,
#  source_name, source_url, enabled, flag_note)
RULES = [
    ("A-F1", "A - fertilizer and rain", "all crops", "all", "top-dressing",
     "rainfall after top-dressing causing loss = null mm; dry days before = null; dry days after = null",
     "Do not trigger a rain-loss warning from an invented threshold.",
     "Not found in BRRI / BARI / BARC / DAE sources checked", "", False, "null values"),
    ("A-F2", "A - fertilizer and rain", "potato", "Rabi", "sprouting, basal",
     "rainfall > 22 mm (period unspecified in source)",
     "Postpone fertilizer application.",
     "DAE/BAMIS National Bulletin 06.11.2024",
     "https://www.bamis.gov.bd/en/bulletin/view/38133/", False, "period missing"),
    ("A-F3", "A - fertilizer and rain", "rice", "Boro, long duration >150 d", "basal to PI",
     "urea split = thirds: basal at land preparation; tiller stage 20-25 d after 1st dose; 5-7 d before PI",
     "Apply urea in three equal splits at those stages.",
     "BAMIS Boro rice page", "https://www.bamis.gov.bd/en/croppnp/1/all/75/", True, ""),
    ("A-F4", "A - fertilizer and rain", "rice", "Boro, short duration <150 d", "basal to PI",
     "urea split = thirds: 15-20 DAT; 30-35 DAT; 5-7 d before PI",
     "Apply urea in three equal splits at those stages.",
     "BAMIS Boro rice page", "https://www.bamis.gov.bd/en/croppnp/1/all/75/", True, ""),
    ("A-F5", "A - fertilizer and rain", "wheat", "Rabi", "basal and three-leaf",
     "basal urea 150-175 kg/ha; top-dress 75-90 kg/ha at three-leaf stage with first irrigation, moist soil",
     "Apply basal at land preparation; top-dress at three-leaf with first irrigation.",
     "BAMIS wheat page", "https://www.bamis.gov.bd/en/croppnp/1/all/9/", True, ""),
    ("A-F6", "A - urea splits, other crops", "potato", "Rabi", "basal and 30-35 DAS",
     "printed urea 160-175 kg/ha at basal and again 160-175 kg/ha at top-dress 30-35 DAS; dose total = null (ambiguous)",
     "Record top-dress timing 30-35 DAS only. Do not sum the two printed figures until DAE confirms.",
     "BAMIS potato guidance (crop page / bulletin)", "", False, "dose total"),
    ("A-F7", "A - urea splits, other crops", "mustard", "Rabi", "before sowing and before flowering",
     "printed urea 125-150 kg/ha before sowing and again 125-150 kg/ha before flowering; dose total = null (ambiguous)",
     "Record the two timings only. Do not sum the printed figures until DAE confirms.",
     "BAMIS mustard guidance (crop page / bulletin)", "", False, "dose total"),
    ("A-F8", "A - urea splits, other crops", "lentil", "Rabi", "basal",
     "basal urea only, 40-45 kg/ha; top-dress = none stated",
     "Apply basal urea only.",
     "BAMIS lentil guidance (crop page / bulletin)", "", True, ""),
    ("A-F9", "A - urea splits, other crops", "maize", "Rabi and Kharif-1", "basal to 40-50 d",
     "urea split = thirds: basal; 25-30 d after germination; 40-50 d after germination",
     "Apply urea in three splits at those stages.",
     "BAMIS maize page", "https://www.bamis.gov.bd/en/croppnp/1/all/8/", True, ""),
    ("A-I1", "A - irrigation, spraying, disease weather", "all crops", "all", "irrigation decision",
     "forecast rainfall to skip or delay irrigation = null mm",
     "No numeric skip rule. Qualitatively, avoid irrigation, fertilizer and pesticide application if heavy rain or cyclone is forecast.",
     "DAE/BAMIS Sitrang advisory (qualitative)", "", False, "numeric part"),
    ("A-I2", "A - irrigation, spraying, disease weather", "rice", "Boro", "~15 DAT to flowering, then flowering to dough",
     "AWD re-irrigation depth: BRRI Knowledge Bank 20 cm below ground; BRRI trial best 15 cm; BAMIS 5-7 cm standing water tillering to panicle. Flowering to dough: 2-4 cm standing water",
     "Conflict flagged. AWD depth rule stays off pending DAE confirmation; do not pick 15 cm or 20 cm silently.",
     "BRRI Rice Knowledge Bank (AWD); Paul et al., Bangladesh Rice Journal 2013, 17(1-2):33-37; BAMIS Boro page",
     "https://www.banglajol.info/index.php/BRJ/article/view/20899 ; https://www.bamis.gov.bd/en/croppnp/1/all/75/", False, "depth conflict"),
    ("A-S1", "A - irrigation, spraying, disease weather", "all crops", "all", "spraying",
     "rain-free hours after spraying = null h; wind speed limit = null",
     "No numeric spray window. Qualitatively, avoid spraying if rain is forecast; spray in fair, cloud-free weather.",
     "DAE/BAMIS advisories (qualitative); no numeric limit found", "", False, ""),
    ("A-D1", "A - irrigation, spraying, disease weather", "potato", "Rabi", "vegetative to tuber bulking",
     "late blight: temperature 16-20 C, cold and humid, fog / dew / drizzle; RH = null %; wet days = null",
     "Warn of late-blight-favourable weather when cold, humid, foggy conditions occur.",
     "BAMIS Crop Weather Calendar of Potato, Bogura region",
     "https://www.bamis.gov.bd/res/public/calendars/2019/11/14/8846.pdf", True, "qualitative"),
    ("A-D2", "A - irrigation, spraying, disease weather", "potato", "Rabi", "late blight risk period",
     "secondary report: night 10-16 C, day 16-23 C, RH > 90%, fog; epidemic in 2-3 d",
     "Flagged as not primary. Do not enable until the primary BARI/DAE text is checked.",
     "BARI via secondary report (not primary)", "", False, ""),
    ("A-D3", "A - irrigation, spraying, disease weather", "rice", "Boro and Aman", "PI to flowering",
     "neck blast: temperature ~25-28 C, RH > 93%, leaf wetness 7-14 h; wet days = null",
     "Warn of neck-blast-favourable weather at PI to flowering under those conditions.",
     "Rashid et al., PLOS One (BRRI authors)",
     "https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0358537", True, ""),
    ("B-H1", "B - harvest", "rice", "Boro and Aman", "maturity",
     "yellow grains >= 80% per panicle",
     "Harvest, thresh immediately, sun-dry 4-5 days.",
     "BARC Handbook of Agricultural Technology 2013, section 1.4, p.20",
     "https://www.slideshare.net/slideshow/hand-book-of-agricultural-technology/38485729", True, ""),
    ("B-H2", "B - harvest", "rice", "Boro and Aman", "maturity",
     "80-85% straw-coloured grains; grain moisture 20-25%; Boro 28-35 d after heading, Aman 32-38 d after heading",
     "Use as supporting maturity check. Flagged: IRRI, not BRRI.",
     "IRRI Rice Knowledge Bank, Harvesting",
     "http://www.knowledgebank.irri.org/training/fact-sheets/item/harvesting-fact-sheet?tmpl=component&print=1", True, ""),
    ("B-H3", "B - harvest", "wheat", "Rabi", "full maturity",
     "full maturity on a sunny day; harvest grain moisture = null %",
     "Harvest at full maturity on a sunny day.",
     "BARC Handbook 2013, section 2.4, p.26 (seed drying); BAMIS wheat page",
     "https://www.bamis.gov.bd/en/croppnp/1/all/9/", True, "qualitative"),
    ("B-H4", "B - harvest", "mustard", "Rabi", "maturity",
     "mature plants >= 80%",
     "Harvest after a rain spell has passed; sun-dry the harvest.",
     "BAMIS / BARC mustard guidance", "", True, ""),
    ("B-H5", "B - harvest", "lentil", "Rabi", "maturity",
     "almost all pods brown",
     "Collect in the morning to reduce shattering.",
     "BAMIS / BARC lentil guidance", "", True, "qualitative"),
    ("B-H6", "B - harvest", "maize", "Rabi and Kharif-1", "maturity",
     "husk dry and black layer formed; commonly harvested at grain moisture 15-25%",
     "Harvest when husk is dry and black layer has formed.",
     "BARC Handbook 2013, section 3.4, p.34", "", True, ""),
    ("B-H7", "B - harvest", "jute", "Kharif", "maturity",
     "110-120 DAS (low confidence)",
     "Do not enable until a primary source is confirmed.",
     "Low-confidence finding; primary source not confirmed", "", False, ""),
    ("B-S1", "B - drying and storage", "rice grain", "Boro and Aman", "storage",
     "grain moisture <= 14%; for 8-12 months storage <= 13%",
     "Dry to at most 14%, or 13% for 8-12 months storage.",
     "IRRI Rice Knowledge Bank, Drying",
     "http://www.knowledgebank.irri.org/step-by-step-production/postharvest/drying?tmpl=component-category&print=1", True, ""),
    ("B-S2", "B - drying and storage", "rice seed", "Boro and Aman", "seed storage",
     "seed moisture < 12%",
     "Dry seed below 12% before storage.",
     "BARC Handbook 2013, rice section", "", True, ""),
    ("B-S3", "B - drying and storage", "rice", "Boro and Aman", "drying",
     "rain during sun-drying",
     "Cover or collect the grain immediately when rain comes.",
     "IRRI Rice Knowledge Bank, Paddy drying systems",
     "http://knowledgebank.irri.org/step-by-step-production/item/paddy-drying-systems", True, ""),
    ("B-S4", "B - drying and storage", "wheat seed", "Rabi", "seed storage",
     "seed moisture < 12%; food-grain storage moisture = null %",
     "Dry seed below 12%. No food-grain storage figure is set.",
     "BARC Handbook 2013, section 2.4, p.26", "", True, "seed only"),
    ("B-S5", "B - drying and storage", "maize", "Rabi and Kharif-1", "drying and storage",
     "cob sun-drying 2-3 d; storage moisture 12-13%",
     "Sun-dry cobs 2-3 days; store at 12-13% moisture.",
     "BARC Handbook 2013, section 3.4, p.34", "", True, ""),
    ("B-S6", "B - drying and storage", "lentil seed", "Rabi", "seed storage",
     "seed storage moisture 8-9% (seed, not food grain)",
     "Store seed at 8-9% moisture.",
     "BAMIS / BARC lentil guidance", "", True, "seed only"),
    ("B-S7", "B - drying and storage", "mustard", "Rabi", "drying and storage",
     "drying days = null; storage moisture = null %",
     "Sun-dry after harvest (B-H4); no drying-day or storage figure is set.",
     "Not found in sources checked", "", False, ""),
    ("B-S8", "B - drying and storage", "jute", "Kharif", "drying and storage",
     "drying = null; storage moisture = null %",
     "No drying or storage rule is set.",
     "Not found in sources checked", "", False, ""),
    ("B-S9", "B - drying and storage", "other crops", "all", "drying",
     "rain-cover advice for non-rice crops = null",
     "Do not copy the rice rain-cover rule to other crops without a source.",
     "Not found in sources checked", "", False, ""),
    ("B-P1", "B - potato lifting and curing", "potato", "Rabi", "maturity",
     "80-90 DAS depending on variety (conflict: another source gives 80-120 DAS); >= 80% plants mature with yellow leaves",
     "Lift when at least 80% of plants are mature; treat the DAS range as variety-dependent.",
     "BAMIS / BARI potato guidance; DAS conflict flagged", "", True, "maturity sign"),
    ("B-P2", "B - potato lifting and curing", "potato", "Rabi", "lifting",
     "dry, sunny weather for lifting; soil moisture = null %",
     "Lift in dry, sunny conditions. No soil-moisture threshold is set.",
     "BAMIS / BARI potato guidance", "", True, "qualitative"),
    ("B-P3", "B - potato lifting and curing", "potato", "Rabi", "pre-harvest",
     "stop irrigation 5-7 d before haulm pulling, or 7-10 d before digging with tops removed",
     "Stop irrigation ahead of haulm pulling or digging as stated.",
     "BAMIS / BARI potato guidance", "", True, ""),
    ("B-P4", "B - potato lifting and curing", "potato", "Rabi", "curing",
     "tubers under soil 7-10 d after haulm removal; then shade, ventilated, at least 3-5 d after lifting (sequence to confirm)",
     "Cure as stated; confirm the exact sequence with DAE before relying on the order.",
     "BAMIS / BARI potato guidance; sequence flagged", "", True, "confirm order"),
    ("B-P5", "B - potato lifting and curing", "potato", "Rabi", "cold storage",
     "cold store 2.5-4.0 C, RH 85-95% (printed figures, OCR caution)",
     "Store at 2.5-4.0 C and 85-95% RH; check the printed source before use.",
     "BARI/BARC potato guidance; OCR caution flagged", "", True, "check print"),
    ("C-X1", "C - extreme weather", "rice", "Boro, haor", "maturity to harvest",
     "flash-flood risk window 20 Mar-15 Apr; early floods 3rd-4th week of Mar, commonly 1st-2nd week of Apr",
     "Plan haor Boro harvest by end of March where possible. 15 April is not a safe end date.",
     "Hossain et al., Sustainability 2023 (IRRI/BRRI authors)",
     "https://econpapers.repec.org/article/gamjsusta/v_3a15_3ay_3a2023_3ai_3a24_3ap_3a16873-_3ad_3a1300764.htm", True, ""),
    ("C-T1", "C - extreme weather", "rice", "Boro", "germination to ripening",
     "weekly average daily minimum temperature critical limits: germination <10 C; seedling/transplant <13 C; physiological PI <15 C; agronomic PI <18 C; reduction division (12-14 d before heading) <19 C; flowering <22 C; ripening <18 C",
     "Warn of cold damage risk when the weekly average daily minimum falls below the stage limit.",
     "Kabir et al., Bangladesh Rice Journal 2015, p.21, Table 1",
     "https://banglajol.info/index.php/BRJ/article/view/28161", True, ""),
    ("C-T2", "C - extreme weather", "rice", "Boro", "booting to heading",
     "BAMIS: morning 12-13 C and day 28-29 C for 5-6 d (conflicts with C-T1)",
     "Disabled until the conflict with Kabir et al. is resolved.",
     "BAMIS Boro page", "https://www.bamis.gov.bd/en/croppnp/1/all/75/", False, "conflict"),
    ("C-T3", "C - extreme weather", "rice", "Boro", "flowering",
     "heat >= 35 C for 1-2 h",
     "Warn of heat damage risk at flowering.",
     "BAMIS Boro guidance", "", True, ""),
    ("C-T4", "C - extreme weather", "rice", "Aus and Aman", "all stages",
     "cold and heat damage thresholds = null",
     "No Aus or Aman temperature-damage rule is set.",
     "Not found in sources checked", "", False, ""),
    ("C-T5", "C - extreme weather", "wheat", "Rabi", "flowering to grain formation",
     "maximum temperature > 30 C warning; cold/frost limit = null",
     "Warn when maximum temperature exceeds 30 C at flowering to grain formation.",
     "BAMIS Crop Weather Calendar of Wheat", "", True, "heat only"),
    ("C-T6", "C - extreme weather", "potato", "Rabi", "tuber formation",
     "temperature > 25 C: tuber formation decreases; 29 C: complete inhibition; frost limit = null",
     "Warn of reduced or stopped tuber formation above those temperatures.",
     "BAMIS potato guidance", "", True, "heat only"),
    ("C-T7", "C - extreme weather", "mustard", "Rabi", "growth stages",
     "heat threshold conflict: maximum >30 C vs >32 C",
     "Disabled until DAE confirms which threshold applies.",
     "BAMIS mustard guidance; conflict flagged", "", False, "conflict"),
    ("C-T8", "C - extreme weather", "lentil", "Rabi", "germination, flowering, pod",
     "germination harmful <10 C or >24 C; flowering/pod affected >32 C; cold limit at flowering = null",
     "Warn outside the germination range and above 32 C at flowering/pod stage.",
     "BAMIS lentil guidance", "", True, ""),
    ("C-T9", "C - extreme weather", "maize", "Rabi and Kharif-1", "germination, flowering",
     "germination <10 C harmful; flowering around >=35 C hampers fertilisation",
     "Warn below 10 C at germination and around 35 C or above at flowering.",
     "BAMIS maize page", "https://www.bamis.gov.bd/en/croppnp/1/all/8/", True, ""),
]

CROP_NODE = {
    "rice": "Rice", "rice grain": "Rice", "rice seed": "Rice",
    "potato": "Potato", "wheat": "Wheat", "wheat seed": "Wheat",
    "mustard": "Mustard", "maize": "Maize", "jute": "Jute",
    "lentil": "Lentil", "lentil seed": "Lentil",
    # "all crops" / "other crops" intentionally unmapped: no Crop edge.
}


def main() -> int:
    from neo4j import GraphDatabase

    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("NEO4J_USER", "neo4j")
    password = os.environ.get("NEO4J_PASSWORD", "")
    if not password:
        print("NEO4J_PASSWORD is required", file=sys.stderr)
        return 2

    driver = GraphDatabase.driver(uri, auth=(user, password))
    with driver.session() as session:
        session.run(
            "CREATE CONSTRAINT rule_id_unique IF NOT EXISTS "
            "FOR (r:Rule) REQUIRE r.rule_id IS UNIQUE"
        )
        for (rule_id, category, crop, season, stage, condition, advice,
             source_name, source_url, enabled, flag) in RULES:
            props = {
                "rule_id": rule_id,
                "category": category,
                "crop": crop,
                "season": season,
                "growth_stage": stage,
                "condition_text": condition,
                "advice": advice,
                "source_name": source_name,
                "source_url": source_url,
                "enabled": enabled,
                "verified": False,
                "flag_note": flag,
            }
            session.run(
                "MERGE (r:Rule {rule_id: $rule_id}) SET r += $props",
                rule_id=rule_id, props=props,
            )
            # Drop any stale HAS_RULE edges, then link to the mapped Crop.
            session.run(
                "MATCH (:Crop)-[e:HAS_RULE]->(r:Rule {rule_id: $rule_id}) DELETE e",
                rule_id=rule_id,
            )
            crop_node = CROP_NODE.get(crop)
            if crop_node:
                session.run(
                    "MATCH (c:Crop {name: $crop_name}), (r:Rule {rule_id: $rule_id}) "
                    "MERGE (c)-[:HAS_RULE]->(r)",
                    crop_name=crop_node, rule_id=rule_id,
                )

        total = session.run("MATCH (r:Rule) RETURN count(r) AS n").single()["n"]
        enabled = session.run(
            "MATCH (r:Rule) WHERE r.enabled = true RETURN count(r) AS n"
        ).single()["n"]
        disabled = session.run(
            "MATCH (r:Rule) WHERE r.enabled = false RETURN count(r) AS n"
        ).single()["n"]
        verified = session.run(
            "MATCH (r:Rule) WHERE r.verified = true RETURN count(r) AS n"
        ).single()["n"]
        edges = session.run(
            "MATCH ()-[e:HAS_RULE]->() RETURN count(e) AS n"
        ).single()["n"]
        crops = session.run(
            "MATCH (c:Crop) RETURN count(c) AS n"
        ).single()["n"]
    driver.close()
    print(f"rules_total={total} enabled={enabled} disabled={disabled} "
          f"verified_true={verified} has_rule_edges={edges} crop_nodes={crops}")
    if total != len(RULES):
        print(f"ERROR: expected {len(RULES)} rules, found {total}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
