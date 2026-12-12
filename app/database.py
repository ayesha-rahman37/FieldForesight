
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, declarative_base

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

DATABASE_URL = os.getenv("DATABASE_URL")
IS_RENDER = os.getenv("RENDER", "").lower() == "true"
IS_PRODUCTION = IS_RENDER or os.getenv("ENVIRONMENT", "").strip().lower() == "production"

if not DATABASE_URL:
    if IS_PRODUCTION:
        raise RuntimeError("DATABASE_URL is required in production")

    DEFAULT_DB_PATH = BASE_DIR / "field_foresight.db"
    DATABASE_URL = f"sqlite:///{DEFAULT_DB_PATH}"

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgres://", "postgresql://", 1
    )

connect_args = {}

if DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

elif DATABASE_URL.startswith("postgresql"):
    connect_args["connect_timeout"] = 15

if IS_PRODUCTION and DATABASE_URL.startswith("sqlite"):
    raise RuntimeError("PostgreSQL is required in production")

try:
    engine = create_engine(
        DATABASE_URL,
        connect_args=connect_args,
        echo=False,
        pool_pre_ping=True,
    )

    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))

    print("Database connection successful")

except Exception:
    if IS_PRODUCTION:
        raise

    print("Database unavailable. Using local SQLite.")

    DEFAULT_DB_PATH = BASE_DIR / "field_foresight.db"
    DATABASE_URL = f"sqlite:///{DEFAULT_DB_PATH}"

    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},
        echo=False,
        pool_pre_ping=True,
    )

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
