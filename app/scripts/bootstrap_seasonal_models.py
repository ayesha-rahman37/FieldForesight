"""Bootstrap seasonal yield models from a fresh clone.

Steps (same pipeline used for the deployed models):
  1. Load ``app/data/training_data_filtered.csv`` into PostgreSQL
     (``historical_yields`` with season, via app.scripts.load_data).
  2. Train one Prophet model per crop + district + season
     (``train_model.train_models``), writing ``*.pkl`` files under
     ``app/data/models/`` and ``model_metadata`` rows (dataset v3).
  3. Verify: metadata count == trained groups in the training report
     and every metadata ``model_path`` exists on disk.

Usage (repo root, PostgreSQL running via docker compose):
    python -m app.scripts.bootstrap_seasonal_models

Model ``.pkl`` files and secrets are gitignored and must never be
committed; re-run this script on every fresh clone / server.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

EXPECTED_GROUPS = 471  # trained groups from training_data_filtered.csv (494 total, 23 skipped <4 obs)


def main() -> int:
    from app.database import SessionLocal
    from app.models.model_metadata import ModelMetadata
    from app.services.seasonal_dataset import DATASET_VERSION
    from app.scripts.load_data import load_data

    print("[1/3] Loading seasonal training data into PostgreSQL...")
    load_data()

    print("[2/3] Training seasonal Prophet models (crop + district + season)...")
    import train_model

    report = train_model.train_models()

    print("[3/3] Verifying model_metadata + .pkl artefacts...")
    db = SessionLocal()
    try:
        rows = (
            db.query(ModelMetadata)
            .filter(ModelMetadata.dataset_version == DATASET_VERSION)
            .all()
        )
    finally:
        db.close()

    repo_root = Path(__file__).resolve().parents[2]
    missing = [
        r.model_path for r in rows if not (repo_root / r.model_path).exists()
    ]
    trained = int(report.get("trained_groups", -1))
    print(f"dataset_version={DATASET_VERSION} trained_groups={trained} "
          f"metadata_rows={len(rows)} missing_files={len(missing)}")
    if missing:
        print("MISSING MODEL FILES:", missing[:5])
        return 1
    if len(rows) != trained:
        print("ERROR: metadata row count does not match trained groups")
        return 1
    if trained != EXPECTED_GROUPS:
        print(f"WARNING: trained {trained} groups, expected {EXPECTED_GROUPS} "
              f"for training_data_filtered.csv at deck time")
    print(f"OK: {trained} seasonal models ready (dataset {DATASET_VERSION}).")
    print("Note: 23 sparse groups (<4 observations) intentionally have no model;")
    print("the prediction API returns a clear 404 for them (no annual fallback).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
