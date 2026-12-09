"""Uploaded files in the database: cv_files.content and registration_documents.content (ddd.md 4.1.2, 4.1.7)

The free hosting (Render) has no persistent disk, so the bytes of a CV or a registration document move
from uploads/ into a BYTEA column of the row that describes them. Files already on disk are copied in.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-09
"""
from pathlib import Path

from alembic import op
import sqlalchemy as sa

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

UPLOADS = Path(__file__).resolve().parents[2] / "uploads"


def _copy_in(table: str, folder: str, where: str = "") -> None:
    conn = op.get_bind()
    rows = conn.execute(sa.text(f"SELECT id, stored_name FROM {table} WHERE content IS NULL {where}")).all()
    for row_id, stored in rows:
        path = UPLOADS / folder / stored
        if path.is_file():
            conn.execute(sa.text(f"UPDATE {table} SET content = :c WHERE id = :id"),
                         {"c": path.read_bytes(), "id": row_id})


def upgrade() -> None:
    op.add_column("cv_files", sa.Column("content", sa.LargeBinary(), nullable=True))
    op.add_column("registration_documents", sa.Column("content", sa.LargeBinary(), nullable=True))
    _copy_in("cv_files", "cv")
    _copy_in("registration_documents", "registration", "AND file_deleted_at IS NULL")


def downgrade() -> None:
    # The bytes are not written back to uploads/: a downgrade loses the stored files.
    op.drop_column("registration_documents", "content")
    op.drop_column("cv_files", "content")
