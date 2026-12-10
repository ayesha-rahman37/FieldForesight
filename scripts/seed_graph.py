#!/usr/bin/env python3
"""Rebuild rule-derived Neo4j content from rulebook/rules.yaml.

Reads rules ONLY through app/services/rulebook_service.py.
Graph stores rule ids and relations only — never advice text:
  (:Rule {rule_id, rulebook_version})-[:FOR_CROP]->(:Crop)
  (:Rule)-[:FOR_SEASON]->(:Season)
  (:Rule)-[:HAS_HAZARD]->(:Hazard)
  (:RuleBookMeta {name:'rulebook', version_hash})
Idempotent: MERGE by id; Rule nodes whose id is not in the rulebook
are deleted. Non-rule-derived seed content (crops, varieties,
symptoms, districts) is not touched here — see graph_service.py.
Treatments/chemicals seeded previously are removed separately
(Phase 4 report lists each removal).
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import rulebook_service  # noqa: E402

SEASON_TOKENS = ("Kharif-1", "Kharif", "Boro", "Aman", "Aus", "Rabi")
ADVICE_PROPS = [
    "advice_en", "advice_bn", "advice", "condition_text", "text_bn",
    "text_en", "crop_season_stage", "source_name", "source_url", "source_doc",
]
CROP_BASE = {
    "rice grain": "Rice", "rice seed": "Rice", "wheat seed": "Wheat",
    "lentil seed": "Lentil", "all crops": None, "other crops": None,
}


CANONICAL_CROPS = ["Rice", "Potato", "Wheat", "Mustard", "Maize", "Jute", "Lentil"]


def _crop_names(rule: dict) -> list[str]:
    """Canonical crops only — segment-level crops (Vegetables, Rice grain
    as its own node, ...) are pruned, never created."""
    raw = str(rule.get("crop") or "").strip()
    if not raw:
        return []
    names: list[str] = []
    for segment in raw.split(","):
        seg = segment.strip().lower()
        if not seg or seg in ("all crops", "other crops"):
            continue
        mapped = CROP_BASE.get(seg)
        if mapped:
            if mapped not in names:
                names.append(mapped)
            continue
        for canon in CANONICAL_CROPS:
            if seg == canon.lower() or seg.startswith(canon.lower() + " "):
                if canon not in names:
                    names.append(canon)
                break
    return names


def _season_names(rule: dict) -> list[str]:
    season = str(rule.get("season") or "")
    return re.findall(r"Kharif-1|Kharif|Boro|Aman|Aus|Rabi", season)


def main() -> int:
    from neo4j import GraphDatabase

    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("NEO4J_USER", "neo4j")
    password = os.environ.get("NEO4J_PASSWORD", "")
    if not password:
        print("NEO4J_PASSWORD is required", file=sys.stderr)
        return 2

    rules = rulebook_service.list_rules()
    version = rulebook_service.rulebook_version()
    ids = [r["id"] for r in rules]
    remove_clause = "".join(f", r.{prop}" for prop in ADVICE_PROPS)

    driver = GraphDatabase.driver(uri, auth=(user, password))
    with driver.session() as session:
        # Delete stale Rule nodes (id not in rulebook).
        deleted = session.run(
            "MATCH (r:Rule) WHERE r.rule_id IS NULL OR NOT r.rule_id IN $ids DETACH DELETE r RETURN count(r) AS n",
            ids=ids,
        ).single()["n"]
        for rule in rules:
            session.run(
                f"MERGE (r:Rule {{rule_id: $id}}) SET r.rulebook_version = $version "
                f"REMOVE {remove_clause[2:]}" if remove_clause else
                "MERGE (r:Rule {rule_id: $id}) SET r.rulebook_version = $version",
                id=rule["id"], version=version,
            )
            for crop_name in _crop_names(rule):
                session.run(
                    "MATCH (r:Rule {rule_id: $id}) MERGE (c:Crop {name: $crop}) "
                    "MERGE (r)-[:FOR_CROP]->(c)",
                    id=rule["id"], crop=crop_name,
                )
            for season_name in _season_names(rule):
                session.run(
                    "MATCH (r:Rule {rule_id: $id}) MERGE (s:Season {name: $season}) "
                    "MERGE (r)-[:FOR_SEASON]->(s)",
                    id=rule["id"], season=season_name,
                )
            if rule.get("hazard"):
                session.run(
                    "MATCH (r:Rule {rule_id: $id}) MERGE (h:Hazard {name: $hazard}) "
                    "MERGE (r)-[:HAS_HAZARD]->(h)",
                    id=rule["id"], hazard=rule["hazard"],
                )
        session.run(
            "MERGE (m:RuleBookMeta {name: 'rulebook'}) "
            "SET m.version_hash = $version, m.updated_at = datetime()",
            version=version,
        )
        counts = session.run(
            "MATCH (r:Rule) RETURN count(r) AS rules"
        ).single()["rules"]
    driver.close()
    print(f"seeded rules={counts} deleted_stale={deleted} version={version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
