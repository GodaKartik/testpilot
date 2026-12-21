from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.generation_provider import Category, Priority

CaseStatus = Literal["draft", "approved", "excluded"]


class ReadModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RunRead(ReadModel):
    id: str
    provider: str
    version: str
    created_at: datetime


class CriterionRead(ReadModel):
    id: str
    code: str
    statement: str
    status: CaseStatus


class ScenarioRead(ReadModel):
    id: str
    code: str
    title: str
    category: Category
    criteria: list[CriterionRead]


class CaseRead(ReadModel):
    id: str
    scenario_id: str
    code: str
    title: str
    reason: str
    steps: list[str]
    expected: str
    category: Category
    priority: Priority
    status: CaseStatus
    criteria: list[CriterionRead]


class AnalysisRead(ReadModel):
    id: str
    requirement_id: str
    requirement_code: str
    revision: int
    statement_snapshot: str
    summary: str
    questions: list[str]
    run: RunRead
    criteria: list[CriterionRead]
    scenarios: list[ScenarioRead]
    cases: list[CaseRead]
    current: bool = False


class GenerateResult(BaseModel):
    generated: int
    unchanged: int


class CaseUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=1, max_length=4000)
    steps: list[str] = Field(min_length=1, max_length=100)
    expected: str = Field(min_length=1, max_length=10000)
    category: Category
    priority: Priority
    status: CaseStatus
    criterion_ids: list[str] | None = Field(default=None, min_length=1, max_length=100)

    @field_validator("title", "reason", "expected", mode="before")
    @classmethod
    def trim_text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("steps")
    @classmethod
    def validate_steps(cls, value: list[str]):
        if any(not step.strip() or len(step) > 4000 for step in value):
            raise ValueError("Steps must contain 1 to 4,000 characters each")
        return [step.strip() for step in value]


class CriterionUpdate(BaseModel):
    statement: str = Field(min_length=1, max_length=10000)
    status: CaseStatus

    @field_validator("statement", mode="before")
    @classmethod
    def trim_statement(cls, value):
        return value.strip() if isinstance(value, str) else value
