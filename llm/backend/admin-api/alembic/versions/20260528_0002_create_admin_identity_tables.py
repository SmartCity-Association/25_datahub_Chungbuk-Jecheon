"""create admin identity tables

Revision ID: 20260528_0002
Revises: 20260527_0001
Create Date: 2026-05-28
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20260528_0002"
down_revision = "20260527_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS admin")

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("external_idp", sa.String(length=120), nullable=False),
        sa.Column("external_subject", sa.String(length=200), nullable=False),
        sa.Column("username", sa.String(length=200), nullable=True),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("display_name", sa.String(length=200), nullable=True),
        sa.Column("user_type", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="active"),
        sa.Column("is_superadmin", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("external_idp", "external_subject", name="uq_admin_users_external_identity"),
        schema="admin",
    )
    op.create_index("ix_admin_users_external_idp", "users", ["external_idp"], schema="admin")
    op.create_index("ix_admin_users_user_type", "users", ["user_type"], schema="admin")
    op.create_index("ix_admin_users_status", "users", ["status"], schema="admin")
    op.create_index("ix_admin_users_email", "users", ["email"], schema="admin")

    op.create_table(
        "organizations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "organization_type",
            sa.String(length=80),
            nullable=False,
            server_default="local_government",
        ),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="active"),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("code", name="uq_admin_organizations_code"),
        schema="admin",
    )
    op.create_index("ix_admin_organizations_status", "organizations", ["status"], schema="admin")
    op.create_index("ix_admin_organizations_type", "organizations", ["organization_type"], schema="admin")

    op.create_table(
        "org_memberships",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="active"),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("role IN ('owner', 'admin', 'member')", name="ck_admin_org_memberships_role"),
        sa.ForeignKeyConstraint(["organization_id"], ["admin.organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["admin.users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "organization_id", name="uq_admin_org_memberships_user_org"),
        schema="admin",
    )
    op.create_index("ix_admin_org_memberships_user_id", "org_memberships", ["user_id"], schema="admin")
    op.create_index(
        "ix_admin_org_memberships_organization_id",
        "org_memberships",
        ["organization_id"],
        schema="admin",
    )
    op.create_index("ix_admin_org_memberships_role", "org_memberships", ["role"], schema="admin")
    op.create_index("ix_admin_org_memberships_status", "org_memberships", ["status"], schema="admin")

    op.execute(
        """
        INSERT INTO admin.organizations (code, name, organization_type)
        VALUES
          ('chungbuk', '충청북도', 'local_government'),
          ('jecheon', '제천시', 'local_government'),
          ('common', '공통 운영', 'operations')
        ON CONFLICT (code) DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_index("ix_admin_org_memberships_status", table_name="org_memberships", schema="admin")
    op.drop_index("ix_admin_org_memberships_role", table_name="org_memberships", schema="admin")
    op.drop_index("ix_admin_org_memberships_organization_id", table_name="org_memberships", schema="admin")
    op.drop_index("ix_admin_org_memberships_user_id", table_name="org_memberships", schema="admin")
    op.drop_table("org_memberships", schema="admin")

    op.drop_index("ix_admin_organizations_type", table_name="organizations", schema="admin")
    op.drop_index("ix_admin_organizations_status", table_name="organizations", schema="admin")
    op.drop_table("organizations", schema="admin")

    op.drop_index("ix_admin_users_email", table_name="users", schema="admin")
    op.drop_index("ix_admin_users_status", table_name="users", schema="admin")
    op.drop_index("ix_admin_users_user_type", table_name="users", schema="admin")
    op.drop_index("ix_admin_users_external_idp", table_name="users", schema="admin")
    op.drop_table("users", schema="admin")
