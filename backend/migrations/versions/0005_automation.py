"""Add Robot Framework suites and execution records.

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("automation_bindings",
                    sa.Column("case_id", sa.String(36), sa.ForeignKey("test_cases.id"), primary_key=True),
                    sa.Column("flow", sa.String(40), nullable=False))
    op.create_table("automation_suites",
                    sa.Column("id", sa.String(36), primary_key=True),
                    sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), nullable=False),
                    sa.Column("name", sa.String(120), nullable=False),
                    sa.Column("cases", sa.JSON(), nullable=False), sa.Column("files", sa.JSON(), nullable=False),
                    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_automation_suites_project_id", "automation_suites", ["project_id"])
    op.create_table("automation_runs",
                    sa.Column("id", sa.String(36), primary_key=True),
                    sa.Column("suite_id", sa.String(36), sa.ForeignKey("automation_suites.id"), nullable=False),
                    sa.Column("status", sa.String(20), nullable=False),
                    sa.Column("results", sa.JSON(), nullable=False), sa.Column("message", sa.Text(), nullable=False),
                    sa.Column("artifacts", sa.JSON(), nullable=False),
                    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_automation_runs_suite_id", "automation_runs", ["suite_id"])


def downgrade():
    op.drop_table("automation_runs")
    op.drop_table("automation_suites")
    op.drop_table("automation_bindings")
