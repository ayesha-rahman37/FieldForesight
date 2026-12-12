"""Add missing v3 forecast columns without rewriting legacy records.

Run without arguments to preview. This helper does not advance Alembic's
revision, load a dataset, or install model files. It is not a replacement
for a complete migration on a new database.
"""

from __future__ import annotations

import argparse
import os

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Connection


# Leave legacy rows unlabeled. In particular, never infer a season or v3
# provenance from an old annual model or yield record.
COLUMNS = {
    "model_metadata": {
        "season": "VARCHAR(20)",
        "dataset_version": "VARCHAR(20)",
        "is_pooled": "BOOLEAN NOT NULL DEFAULT FALSE",
    },
    "historical_yields": {
        "season": "VARCHAR(20)",
        "source_name": "VARCHAR(255)",
        "source_url": "VARCHAR(512)",
        "qa_flag": "VARCHAR(512)",
    },
    "prediction_history": {"season": "VARCHAR(20)"},
    "processed_dataset": {"season": "VARCHAR(20)"},
}


def repair(conn: Connection, *, apply: bool = False) -> list[str]:
    dialect = conn.dialect.name
    if dialect not in {"postgresql", "sqlite"}:
        raise ValueError(f"Unsupported database dialect: {dialect}")
    schema = inspect(conn)
    tables = set(schema.get_table_names())
    missing_tables = sorted(set(COLUMNS) - tables)
    if missing_tables:
        raise RuntimeError(f"Not a recognized FieldForesight schema; missing: {missing_tables}")

    statements: list[str] = []
    guard = "IF NOT EXISTS " if dialect == "postgresql" else ""
    for table, required in COLUMNS.items():
        existing = {column["name"] for column in schema.get_columns(table)}
        for name, definition in required.items():
            if name not in existing:
                statements.append(f'ALTER TABLE "{table}" ADD COLUMN {guard}"{name}" {definition}')

    if apply and statements:
        if dialect == "postgresql":
            conn.execute(text("SET LOCAL lock_timeout = '3s'"))
        for statement in statements:
            conn.execute(text(statement))
    return statements


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Commit the additive column changes")
    args = parser.parse_args()
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        parser.error("DATABASE_URL must be explicitly provided in the environment")
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.begin() as conn:
            changes = repair(conn, apply=args.apply)
        for statement in changes:
            print(statement)
        mode = "Applied" if args.apply else "Previewed"
        print(f"{mode} {len(changes)} column additions. No records deleted or relabeled.")
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
