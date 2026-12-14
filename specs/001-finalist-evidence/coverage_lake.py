"""Create a reproducible Delta Lake evidence snapshot from the public training report."""
import argparse, hashlib, json, subprocess
from pathlib import Path
import pyarrow as pa
from deltalake import DeltaTable, write_deltalake

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("output",type=Path)
args=parser.parse_args()
if args.output.exists():
    raise SystemExit("Choose a new output directory")
raw=Path("app/data/models/seasonal_training_report.json").read_bytes()
report=json.loads(raw)
records=[dict(crop=row["crop"].lower(),district=row["region"],season=row["season"],
              trained=group=="trained") for group in ("trained","skipped") for row in report[group]]
keys={(r["crop"],r["district"],r["season"]) for r in records}
assert len(keys)==len(records)==report["total_groups"]
assert sum(r["trained"] for r in records)==report["trained_groups"]
commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
digest=hashlib.sha256(raw).hexdigest()
write_deltalake(str(args.output),pa.Table.from_pylist(records))
write_deltalake(str(args.output),pa.Table.from_pylist([
    dict(r,source_sha256=digest,source_commit=commit) for r in records
]),mode="overwrite",schema_mode="overwrite")
latest=DeltaTable(str(args.output))
assert latest.version()==1
current=latest.to_pyarrow_table(engine="datafusion").to_pylist()
assert {r["source_commit"] for r in current}=={commit}
assert {r["source_sha256"] for r in current}=={digest}
latest.load_as_version(0)
past=latest.to_pyarrow_table(engine="datafusion").to_pylist()
assert {tuple(sorted(r.items())) for r in past}=={tuple(sorted(r.items())) for r in records}
assert {tuple(sorted({k:r[k] for k in records[0]}.items())) for r in current}=={tuple(sorted(r.items())) for r in past}
print(json.dumps({"verified_versions":[0,1],"commit":commit,"source_sha256":digest,
                  "trained":report["trained_groups"],"skipped":report["skipped_groups"],
                  "unique_groups":len(keys)}))
