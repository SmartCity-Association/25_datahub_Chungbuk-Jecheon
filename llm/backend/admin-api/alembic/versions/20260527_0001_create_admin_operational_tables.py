"""create admin operational tables

Revision ID: 20260527_0001
Revises:
Create Date: 2026-05-27
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20260527_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS admin")

    op.create_table(
        "data_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("source_type", sa.String(length=50), nullable=False),
        sa.Column("source_key", sa.String(length=300), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="active"),
        sa.Column("owner_department", sa.String(length=200), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("document_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("integrated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("source_key", name="uq_admin_data_sources_source_key"),
        schema="admin",
    )
    op.create_index("ix_admin_data_sources_source_type", "data_sources", ["source_type"], schema="admin")
    op.create_index("ix_admin_data_sources_status", "data_sources", ["status"], schema="admin")
    op.create_index("ix_admin_data_sources_integrated_at", "data_sources", ["integrated_at"], schema="admin")

    op.create_table(
        "data_source_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("data_source_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_id", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="queued"),
        sa.Column("total_items", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("success_items", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_items", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["data_source_id"], ["admin.data_sources.id"], ondelete="CASCADE"),
        schema="admin",
    )
    op.create_index("ix_admin_data_source_runs_data_source_id", "data_source_runs", ["data_source_id"], schema="admin")
    op.create_index("ix_admin_data_source_runs_status", "data_source_runs", ["status"], schema="admin")
    op.create_index("ix_admin_data_source_runs_job_id", "data_source_runs", ["job_id"], schema="admin")

    op.create_table(
        "kpi_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("event_key", sa.String(length=200), nullable=True),
        sa.Column("user_id", sa.String(length=120), nullable=True),
        sa.Column("department", sa.String(length=200), nullable=True),
        sa.Column("subject_type", sa.String(length=80), nullable=True),
        sa.Column("subject_id", sa.String(length=120), nullable=True),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        schema="admin",
    )
    op.create_index("ix_admin_kpi_events_event_type", "kpi_events", ["event_type"], schema="admin")
    op.create_index("ix_admin_kpi_events_occurred_at", "kpi_events", ["occurred_at"], schema="admin")
    op.create_index("ix_admin_kpi_events_department", "kpi_events", ["department"], schema="admin")
    op.create_index(
        "uq_admin_kpi_events_event_key",
        "kpi_events",
        ["event_key"],
        unique=True,
        schema="admin",
        postgresql_where=sa.text("event_key IS NOT NULL"),
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("actor_user_id", sa.String(length=120), nullable=True),
        sa.Column("actor_role", sa.String(length=80), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("resource_type", sa.String(length=80), nullable=False),
        sa.Column("resource_id", sa.String(length=120), nullable=True),
        sa.Column("ip_address", sa.String(length=80), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        schema="admin",
    )
    op.create_index("ix_admin_audit_logs_action", "audit_logs", ["action"], schema="admin")
    op.create_index("ix_admin_audit_logs_resource", "audit_logs", ["resource_type", "resource_id"], schema="admin")
    op.create_index("ix_admin_audit_logs_created_at", "audit_logs", ["created_at"], schema="admin")

    op.create_table(
        "document_actions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action_type", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="queued"),
        sa.Column("requested_by", sa.String(length=120), nullable=True),
        sa.Column("job_id", sa.String(length=120), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        schema="admin",
    )
    op.create_index("ix_admin_document_actions_document_id", "document_actions", ["document_id"], schema="admin")
    op.create_index("ix_admin_document_actions_action_type", "document_actions", ["action_type"], schema="admin")
    op.create_index("ix_admin_document_actions_status", "document_actions", ["status"], schema="admin")


def downgrade() -> None:
    op.drop_index("ix_admin_document_actions_status", table_name="document_actions", schema="admin")
    op.drop_index("ix_admin_document_actions_action_type", table_name="document_actions", schema="admin")
    op.drop_index("ix_admin_document_actions_document_id", table_name="document_actions", schema="admin")
    op.drop_table("document_actions", schema="admin")

    op.drop_index("ix_admin_audit_logs_created_at", table_name="audit_logs", schema="admin")
    op.drop_index("ix_admin_audit_logs_resource", table_name="audit_logs", schema="admin")
    op.drop_index("ix_admin_audit_logs_action", table_name="audit_logs", schema="admin")
    op.drop_table("audit_logs", schema="admin")

    op.drop_index("uq_admin_kpi_events_event_key", table_name="kpi_events", schema="admin")
    op.drop_index("ix_admin_kpi_events_department", table_name="kpi_events", schema="admin")
    op.drop_index("ix_admin_kpi_events_occurred_at", table_name="kpi_events", schema="admin")
    op.drop_index("ix_admin_kpi_events_event_type", table_name="kpi_events", schema="admin")
    op.drop_table("kpi_events", schema="admin")

    op.drop_index("ix_admin_data_source_runs_job_id", table_name="data_source_runs", schema="admin")
    op.drop_index("ix_admin_data_source_runs_status", table_name="data_source_runs", schema="admin")
    op.drop_index("ix_admin_data_source_runs_data_source_id", table_name="data_source_runs", schema="admin")
    op.drop_table("data_source_runs", schema="admin")

    op.drop_index("ix_admin_data_sources_integrated_at", table_name="data_sources", schema="admin")
    op.drop_index("ix_admin_data_sources_status", table_name="data_sources", schema="admin")
    op.drop_index("ix_admin_data_sources_source_type", table_name="data_sources", schema="admin")
    op.drop_table("data_sources", schema="admin")
