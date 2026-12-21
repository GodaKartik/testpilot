from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.coverage import CoverageCounts

ExportFormat = Literal["pdf", "xlsx", "csv", "md"]


class DocumentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)

    @field_validator("title", mode="before")
    @classmethod
    def trim_title(cls, value):
        return value.strip() if isinstance(value, str) else value


class SnapshotAdvice(BaseModel):
    provider: str
    version: str
    cause: str
    summary: str
    suggested_checks: list[str]


class SnapshotExecution(BaseModel):
    run_id: str
    suite_name: str
    status: str
    created_at: datetime
    matches_current: bool
    elapsed_ms: int
    analysis: SnapshotAdvice | None = None


class SnapshotCriterion(BaseModel):
    code: str
    statement: str
    status: str


class SnapshotScenario(BaseModel):
    code: str
    title: str
    category: str
    criterion_codes: list[str]


class SnapshotCase(BaseModel):
    code: str
    title: str
    reason: str
    steps: list[str]
    expected: str
    category: str
    priority: str
    scenario_code: str
    criterion_codes: list[str]
    executions: list[SnapshotExecution]


class SnapshotRequirement(BaseModel):
    code: str
    statement: str
    source_text: str
    source_location: str
    document_id: str
    filename: str
    criteria: list[SnapshotCriterion]
    scenarios: list[SnapshotScenario]
    cases: list[SnapshotCase]


class DocumentSnapshot(BaseModel):
    project_name: str
    project_description: str
    requirement_counts: CoverageCounts
    criterion_counts: CoverageCounts
    case_counts: CoverageCounts
    requirements: list[SnapshotRequirement]


class DocumentSummary(BaseModel):
    id: str
    title: str
    created_at: datetime
    requirement_count: int
    case_count: int


class DocumentRead(DocumentSummary):
    snapshot: DocumentSnapshot
