"""Record optional OpenAI provider usage.

Revision ID: 0008
Revises: 0007
"""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("llm_usage",
                    sa.Column("id", sa.String(36), primary_key=True),
                    sa.Column("project_id", sa.String(36), sa.ForeignKey("projects.id"), nullable=False),
                    sa.Column("feature", sa.String(30), nullable=False),
                    sa.Column("model", sa.String(100), nullable=False),
                    sa.Column("prompt_version", sa.String(40), nullable=False),
                    sa.Column("status", sa.String(30), nullable=False),
                    sa.Column("attempts", sa.Integer(), nullable=False),
                    sa.Column("input_tokens", sa.Integer(), nullable=True),
                    sa.Column("output_tokens", sa.Integer(), nullable=True),
                    sa.Column("total_tokens", sa.Integer(), nullable=True),
                    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_llm_usage_project_id", "llm_usage", ["project_id"])


def downgrade():
    op.drop_table("llm_usage")
