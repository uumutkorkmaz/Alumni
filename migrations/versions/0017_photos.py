"""Photos: a profile photo for every user and an image for every announcement (ddd.md 4.1.12)

Like the CVs (migration 0016) the bytes live in the row, because the free hosting has no lasting disk.
The type is decided from the file's first bytes (JPEG, PNG or WebP), never from the browser.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-10
"""
from alembic import op
import sqlalchemy as sa

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

TYPES = "('image/jpeg', 'image/png', 'image/webp')"


def upgrade() -> None:
    op.add_column("users", sa.Column("photo", sa.LargeBinary(), nullable=True))
    op.add_column("users", sa.Column("photo_type", sa.String(20), nullable=True))
    op.add_column("users", sa.Column("photo_updated_at", sa.TIMESTAMP(), nullable=True))
    op.create_check_constraint(
        "ck_users_photo", "users",
        f"(photo IS NULL AND photo_type IS NULL) OR (photo IS NOT NULL AND photo_type IN {TYPES})",
    )
    op.add_column("announcements", sa.Column("image", sa.LargeBinary(), nullable=True))
    op.add_column("announcements", sa.Column("image_type", sa.String(20), nullable=True))
    op.create_check_constraint(
        "ck_announcements_image", "announcements",
        f"(image IS NULL AND image_type IS NULL) OR (image IS NOT NULL AND image_type IN {TYPES})",
    )


def downgrade() -> None:
    op.drop_constraint("ck_announcements_image", "announcements", type_="check")
    op.drop_column("announcements", "image_type")
    op.drop_column("announcements", "image")
    op.drop_constraint("ck_users_photo", "users", type_="check")
    op.drop_column("users", "photo_updated_at")
    op.drop_column("users", "photo_type")
    op.drop_column("users", "photo")
