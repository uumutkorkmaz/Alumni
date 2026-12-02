"""map: geocoded places, a cache of OpenStreetMap (Nominatim) answers (ddd.md 4.1.10)

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-02
"""
from alembic import op
import sqlalchemy as sa

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "geo_places",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("place_key", sa.String(150), nullable=False),
        sa.Column("query", sa.String(150), nullable=False),
        sa.Column("display_name", sa.String(300), nullable=True),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("lon", sa.Float(), nullable=True),
        sa.Column("found", sa.Boolean(), nullable=False),
        sa.Column("looked_up_at", sa.TIMESTAMP(), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.UniqueConstraint("place_key", name="uq_geo_places_place_key"),
        sa.CheckConstraint(
            "NOT found OR (lat BETWEEN -90 AND 90 AND lon BETWEEN -180 AND 180)", name="ck_geo_places_coordinates"
        ),
    )


def downgrade() -> None:
    op.drop_table("geo_places")
