from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

RequirementStatus = Literal["draft", "approved", "excluded"]


class SourceBlock(BaseModel):
    location: str
    text: str


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    filename: str
    media_type: str
    size: int
    created_at: datetime


class DocumentDetail(DocumentRead):
    blocks: list[SourceBlock]


class RequirementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    document_id: str
    code: str
    position: int
    statement: str
    source_text: str
    source_location: str
    status: RequirementStatus
    updated_at: datetime


class RequirementUpdate(BaseModel):
    statement: str = Field(min_length=1, max_length=10000)
    status: RequirementStatus

    @field_validator("statement", mode="before")
    @classmethod
    def trim_statement(cls, value):
        return value.strip() if isinstance(value, str) else value
