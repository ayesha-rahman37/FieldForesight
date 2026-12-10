"""replace annual yield model with seasonal crop+region+season model

Historical yield rows now carry a season and are unique on
(crop, region, season, year). The old annual rows cannot be assigned a
season honestly, so they are removed; ``app/scripts/load_data.py``
reloads the v2 seasonal dataset. Old annual ``model_metadata`` rows are
deleted as required before retraining.

Revision ID: f6a7b8c9d0e1
Revises: d4e5f6a7b8c9
Create Date: 2026-12-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f6a7b8c9d0e1"
down_revision: Union[str, None] = "d4e5f6a7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ---------------------------------------------------------------
    # historical_yields: season + source/QA traceability
    # ---------------------------------------------------------------
    op.add_column(
        "historical_yields",
        sa.Column("season", sa.String(length=20), nullable=True),
    )
    op.add_column(
        "historical_yields",
        sa.Column("source_name", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "historical_yields",
        sa.Column("source_url", sa.String(length=512), nullable=True),
    )
    op.add_column(
        "historical_yields",
        sa.Column("qa_flag", sa.String(length=512), nullable=True),
    )
    # Annual rows have no season and must not survive as fake seasonal data.
    op.execute("DELETE FROM historical_yields")
    op.alter_column(
        "historical_yields",
        "season",
        existing_type=sa.String(length=20),
        nullable=False,
    )
    op.create_unique_constraint(
        "uq_historical_yield_crop_region_season_year",
        "historical_yields",
        ["crop_id", "region_id", "season", "year"],
    )

    # ---------------------------------------------------------------
    # model_metadata: version by crop + region + season + dataset
    # ---------------------------------------------------------------
    op.add_column(
        "model_metadata",
        sa.Column("season", sa.String(length=20), nullable=True),
    )
    op.add_column(
        "model_metadata",
        sa.Column("dataset_version", sa.String(length=20), nullable=True),
    )
    op.add_column(
        "model_metadata",
        sa.Column(
            "is_pooled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    # Requirement 7: delete old annual model metadata before retraining.
    op.execute("DELETE FROM model_metadata")
    op.alter_column(
        "model_metadata",
        "season",
        existing_type=sa.String(length=20),
        nullable=False,
    )
    op.alter_column(
        "model_metadata",
        "dataset_version",
        existing_type=sa.String(length=20),
        nullable=False,
        server_default="v2",
    )
    op.create_unique_constraint(
        "uq_model_metadata_crop_region_season_dataset",
        "model_metadata",
        ["crop", "region", "season", "dataset_version"],
    )

    # ---------------------------------------------------------------
    # prediction_history: remember the season used for a prediction
    # ---------------------------------------------------------------
    op.add_column(
        "prediction_history",
        sa.Column("season", sa.String(length=20), nullable=True),
    )

    # ---------------------------------------------------------------
    # processed_dataset is derived training output; rebuild with season
    # ---------------------------------------------------------------
    op.add_column(
        "processed_dataset",
        sa.Column("season", sa.String(length=20), nullable=True),
    )
    op.execute("DELETE FROM processed_dataset")
    op.alter_column(
        "processed_dataset",
        "season",
        existing_type=sa.String(length=20),
        nullable=False,
    )

    # Cached predictions from the old annual models must not be served.
    op.execute("DELETE FROM forecast_cache")


def downgrade() -> None:
    op.drop_column("prediction_history", "season")
    op.execute("DELETE FROM forecast_cache")

    op.drop_constraint(
        "uq_model_metadata_crop_region_season_dataset",
        "model_metadata",
        type_="unique",
    )
    op.drop_column("model_metadata", "is_pooled")
    op.drop_column("model_metadata", "dataset_version")
    op.drop_column("model_metadata", "season")

    op.drop_column("processed_dataset", "season")

    op.drop_constraint(
        "uq_historical_yield_crop_region_season_year",
        "historical_yields",
        type_="unique",
    )
    op.drop_column("historical_yields", "qa_flag")
    op.drop_column("historical_yields", "source_url")
    op.drop_column("historical_yields", "source_name")
    op.drop_column("historical_yields", "season")
    # The old annual rows are not restored; rerun load_data for seed data.
