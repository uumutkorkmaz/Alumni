"""password reset by email: a second purpose for email_tokens (ddd.md 4.1.9)

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-02
"""
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_email_tokens_purpose", "email_tokens", type_="check")
    op.create_check_constraint(
        "ck_email_tokens_purpose", "email_tokens", "purpose IN ('verify_email', 'reset_password')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM email_tokens WHERE purpose = 'reset_password'")
    op.drop_constraint("ck_email_tokens_purpose", "email_tokens", type_="check")
    op.create_check_constraint("ck_email_tokens_purpose", "email_tokens", "purpose IN ('verify_email')")
