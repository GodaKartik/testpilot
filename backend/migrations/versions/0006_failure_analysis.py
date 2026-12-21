"""Store local failure analyses.

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("failure_analyses",
                    sa.Column("id", sa.String(36), primary_key=True),
                    sa.Column("run_id", sa.String(36), sa.ForeignKey("automation_runs.id"), nullable=False),
                    sa.Column("provider", sa.String(40), nullable=False),
                    sa.Column("version", sa.String(40), nullable=False),
                    sa.Column("items", sa.JSON(), nullable=False),
                    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_failure_analyses_run_id", "failure_analyses", ["run_id"])


def downgrade():
    op.drop_table("failure_analyses")
