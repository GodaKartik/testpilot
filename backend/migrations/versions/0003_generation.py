"""Add generated test design and traceability.

Revision ID: 0003
Revises: 0002
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def identifier():
    return sa.Column("id", sa.String(36), primary_key=True)


def reference(name, target, **kwargs):
    return sa.Column(name, sa.String(36), sa.ForeignKey(target), nullable=False, **kwargs)


def string(name, length):
    return sa.Column(name, sa.String(length), nullable=False)


def text(name):
    return sa.Column(name, sa.Text(), nullable=False)


def upgrade():
    op.create_table("generation_runs", identifier(), reference("project_id", "projects.id"),
                    string("provider", 40), string("version", 40),
                    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_generation_runs_project_id", "generation_runs", ["project_id"])
    op.create_table("requirement_analyses", identifier(), reference("run_id", "generation_runs.id"),
                    reference("requirement_id", "requirements.id"), sa.Column("revision", sa.Integer(), nullable=False),
                    string("requirement_code", 50), text("statement_snapshot"), text("summary"),
                    sa.Column("questions", sa.JSON(), nullable=False), sa.UniqueConstraint("requirement_id", "revision"))
    op.create_index("ix_requirement_analyses_run_id", "requirement_analyses", ["run_id"])
    op.create_index("ix_requirement_analyses_requirement_id", "requirement_analyses", ["requirement_id"])
    op.create_table("acceptance_criteria", identifier(), reference("analysis_id", "requirement_analyses.id"),
                    string("code", 60), text("statement"), sa.UniqueConstraint("analysis_id", "code"))
    op.create_index("ix_acceptance_criteria_analysis_id", "acceptance_criteria", ["analysis_id"])
    op.create_table("test_scenarios", identifier(), reference("analysis_id", "requirement_analyses.id"),
                    string("code", 60), text("title"), string("category", 30),
                    sa.UniqueConstraint("analysis_id", "code"))
    op.create_index("ix_test_scenarios_analysis_id", "test_scenarios", ["analysis_id"])
    op.create_table("test_cases", identifier(), reference("analysis_id", "requirement_analyses.id"),
                    reference("scenario_id", "test_scenarios.id"), string("code", 60), text("title"),
                    text("reason"), sa.Column("steps", sa.JSON(), nullable=False), text("expected"),
                    string("category", 30), string("priority", 20), string("status", 20),
                    sa.UniqueConstraint("analysis_id", "code"))
    op.create_index("ix_test_cases_analysis_id", "test_cases", ["analysis_id"])
    op.create_table("scenario_criteria",
                    sa.Column("scenario_id", sa.String(36), sa.ForeignKey("test_scenarios.id"), primary_key=True),
                    sa.Column("criterion_id", sa.String(36), sa.ForeignKey("acceptance_criteria.id"), primary_key=True))
    op.create_table("case_criteria",
                    sa.Column("case_id", sa.String(36), sa.ForeignKey("test_cases.id"), primary_key=True),
                    sa.Column("criterion_id", sa.String(36), sa.ForeignKey("acceptance_criteria.id"), primary_key=True))


def downgrade():
    for table in ("case_criteria", "scenario_criteria", "test_cases", "test_scenarios",
                  "acceptance_criteria", "requirement_analyses", "generation_runs"):
        op.drop_table(table)
