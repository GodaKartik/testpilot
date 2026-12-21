from datetime import datetime
from uuid import uuid4

from sqlalchemy import Column, DateTime, ForeignKey, Integer, JSON, String, Table, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models import utc_now
from app.requirements_models import Requirement


def new_id() -> str:
    return str(uuid4())


scenario_criteria = Table(
    "scenario_criteria", Base.metadata,
    Column("scenario_id", ForeignKey("test_scenarios.id"), primary_key=True),
    Column("criterion_id", ForeignKey("acceptance_criteria.id"), primary_key=True),
)
case_criteria = Table(
    "case_criteria", Base.metadata,
    Column("case_id", ForeignKey("test_cases.id"), primary_key=True),
    Column("criterion_id", ForeignKey("acceptance_criteria.id"), primary_key=True),
)


class GenerationRun(Base):
    __tablename__ = "generation_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    provider: Mapped[str] = mapped_column(String(40))
    version: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class RequirementAnalysis(Base):
    __tablename__ = "requirement_analyses"
    __table_args__ = (UniqueConstraint("requirement_id", "revision"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    run_id: Mapped[str] = mapped_column(ForeignKey("generation_runs.id"), index=True)
    requirement_id: Mapped[str] = mapped_column(ForeignKey("requirements.id"), index=True)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    requirement_code: Mapped[str] = mapped_column(String(50))
    statement_snapshot: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    questions: Mapped[list[str]] = mapped_column(JSON)
    run: Mapped[GenerationRun] = relationship()
    requirement: Mapped["Requirement"] = relationship()
    criteria: Mapped[list["AcceptanceCriterion"]] = relationship(back_populates="analysis", cascade="all, delete-orphan", order_by="AcceptanceCriterion.code")
    scenarios: Mapped[list["TestScenario"]] = relationship(back_populates="analysis", cascade="all, delete-orphan", order_by="TestScenario.code")
    cases: Mapped[list["TestCase"]] = relationship(back_populates="analysis", cascade="all, delete-orphan", order_by="TestCase.code")


class AcceptanceCriterion(Base):
    __tablename__ = "acceptance_criteria"
    __table_args__ = (UniqueConstraint("analysis_id", "code"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    analysis_id: Mapped[str] = mapped_column(ForeignKey("requirement_analyses.id"), index=True)
    code: Mapped[str] = mapped_column(String(60))
    statement: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    analysis: Mapped[RequirementAnalysis] = relationship(back_populates="criteria")


class TestScenario(Base):
    __tablename__ = "test_scenarios"
    __table_args__ = (UniqueConstraint("analysis_id", "code"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    analysis_id: Mapped[str] = mapped_column(ForeignKey("requirement_analyses.id"), index=True)
    code: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(30))
    analysis: Mapped[RequirementAnalysis] = relationship(back_populates="scenarios")
    criteria: Mapped[list[AcceptanceCriterion]] = relationship(secondary=scenario_criteria)


class TestCase(Base):
    __tablename__ = "test_cases"
    __table_args__ = (UniqueConstraint("analysis_id", "code"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    analysis_id: Mapped[str] = mapped_column(ForeignKey("requirement_analyses.id"), index=True)
    scenario_id: Mapped[str] = mapped_column(ForeignKey("test_scenarios.id"))
    code: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    steps: Mapped[list[str]] = mapped_column(JSON)
    expected: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(30))
    priority: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="draft")
    analysis: Mapped[RequirementAnalysis] = relationship(back_populates="cases")
    criteria: Mapped[list[AcceptanceCriterion]] = relationship(secondary=case_criteria)
