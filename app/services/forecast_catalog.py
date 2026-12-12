"""Select the trusted, read-only v3 model catalog when deployed."""
from contextlib import contextmanager
from functools import lru_cache
import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

CATALOG_DIR = Path(__file__).resolve().parents[1] / 'data' / 'models' / 'release-v3'


@lru_cache(maxsize=1)
def _catalog_engine():
    uri = (CATALOG_DIR / 'catalog.sqlite3').resolve().as_uri()
    return create_engine(f'sqlite:///{uri}?mode=ro&uri=true')


@contextmanager
def forecast_catalog(fallback: Session):
    if os.getenv('FIELD_FORECAST_CATALOG') != '1':
        yield fallback
        return
    if not (CATALOG_DIR / 'READY').is_file() or not (CATALOG_DIR / 'catalog.sqlite3').is_file():
        raise RuntimeError('The deployment model catalog is not ready')
    with Session(_catalog_engine()) as catalog:
        yield catalog
