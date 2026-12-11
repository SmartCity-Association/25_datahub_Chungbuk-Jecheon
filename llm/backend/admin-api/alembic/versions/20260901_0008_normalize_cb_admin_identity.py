"""normalize the Chungbuk administrator identity

Revision ID: 20260901_0008
Revises: 20260624_0007
Create Date: 2026-09-01
"""

from __future__ import annotations

from alembic import op

revision = "20260901_0008"
down_revision = "20260624_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Keycloak is the only authority for super_admin. Keep the legacy column
    # non-authoritative and false for all existing rows.
    op.execute("UPDATE admin.users SET is_superadmin = FALSE WHERE is_superadmin IS TRUE")
    op.execute(
        """
        UPDATE admin.users
        SET username = 'cb_admin',
            updated_at = NOW()
        WHERE username = 'chungbuk-admin'
        """
    )


def downgrade() -> None:
    # The username change is intentionally reversible; legacy privilege flags
    # cannot be reconstructed safely and therefore remain false.
    op.execute(
        """
        UPDATE admin.users
        SET username = 'chungbuk-admin',
            updated_at = NOW()
        WHERE username = 'cb_admin'
        """
    )
