"""Build the seasonal model catalog in an isolated SQLite database.

Run after installing dependencies, never against the serving database.
All model outputs stay in the deployment image's ignored models directory.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CATALOG_DIR = ROOT / 'app' / 'data' / 'models' / 'release-v3'
CATALOG_PATH = CATALOG_DIR / 'catalog.sqlite3'
EXPECTED_GROUPS = 471


def main() -> int:
    if CATALOG_DIR.exists():
        raise RuntimeError('Build the model catalog in a fresh checkout; refusing to overwrite the existing catalog.')
    CATALOG_DIR.mkdir(parents=True)
    # These overrides apply to this child process only and predate any ORM
    # import; the training loader must never see the production URL.
    os.environ['DATABASE_URL'] = f'sqlite:///{CATALOG_PATH.as_posix()}'
    os.environ['ENVIRONMENT'] = 'development'
    os.environ['RENDER'] = 'false'
    os.environ['FIELD_MODEL'] = 'regression'

    from app.database import Base, SessionLocal, engine
    from app.models.model_metadata import ModelMetadata
    from app.scripts.load_data import load_data
    from app.services.seasonal_dataset import DATASET_VERSION
    import train_model

    if engine.dialect.name != 'sqlite' or Path(engine.url.database).resolve() != CATALOG_PATH:
        raise RuntimeError('Training database isolation check failed')
    Base.metadata.create_all(engine)
    load_data()
    train_model.MODEL_DIR = str(CATALOG_DIR)
    train_model.REPORT_PATH = str(CATALOG_DIR / 'seasonal_training_report.json')
    report = train_model.train_models()
    with SessionLocal() as db:
        paths = db.query(ModelMetadata.model_path).filter(ModelMetadata.dataset_version == DATASET_VERSION).all()
    if report['trained_groups'] != EXPECTED_GROUPS or len(paths) != EXPECTED_GROUPS:
        raise RuntimeError(f'Expected {EXPECTED_GROUPS} trained model groups')
    for (path,) in paths:
        candidate = (ROOT / path).resolve()
        if not candidate.is_relative_to(CATALOG_DIR) or candidate.suffix != '.pkl' or not candidate.is_file():
            raise RuntimeError('Model catalog refers to an invalid file')
    (CATALOG_DIR / 'READY').touch()
    print(f'Built {len(paths)} isolated regression v3 models')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
