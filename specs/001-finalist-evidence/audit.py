"""Run from repository root with local audit dependencies available."""
import json
import os
import sys
import tempfile
from pathlib import Path
import duckdb
sys.path.insert(0, str(Path.cwd()))
with tempfile.TemporaryDirectory(prefix="ff-audit-chroma-") as root:
    os.environ["RAG_CHROMA_DIR"] = root
    from app.scripts.build_rag_index import build_rag_index
    from app.services.rag_service import retrieve
    build_rag_index()
    for crop, question in [("rice","rice blast leaf disease"),("wheat","wheat blast and heat stress"),("potato","আলুর নাবি ধসা")]:
        rows=retrieve(question,crop=crop,k=3)
        assert rows and all(row["crop"]==crop and row["title"] and row["source"] and not row["text"].startswith("Document: ") for row in rows),crop
        print(f"PASS {crop}: {len(rows)} cited passages")

report=json.loads(Path("app/data/models/seasonal_training_report.json").read_text())
out=Path(sys.argv[1])
if out.exists():
    raise SystemExit("Use a fresh DuckDB output path.")
with duckdb.connect(str(out)) as db:
    db.execute("CREATE TABLE training_coverage(crop VARCHAR, district VARCHAR, season VARCHAR, trained BOOLEAN, PRIMARY KEY(crop,district,season))")
    rows=[(i["crop"],i["region"],i["season"],kind=="trained") for kind in ("trained","skipped") for i in report[kind]]
    db.executemany("INSERT INTO training_coverage VALUES (?,?,?,?)",rows)
    trained,skipped,total=db.sql("SELECT count_if(trained), count_if(NOT trained), count(*) FROM training_coverage").fetchall()[0]
    assert (trained,skipped,total)==(report["trained_groups"],report["skipped_groups"],report["total_groups"])
    for row in db.sql("SELECT crop,count_if(trained),count_if(NOT trained) FROM training_coverage GROUP BY crop ORDER BY crop").fetchall():
        print(*row,sep=" | ")
    print(f"PASS warehouse QA: {trained} trained, {skipped} skipped, {total} unique groups")
