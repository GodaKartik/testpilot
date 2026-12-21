from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_session
from app.llm_config import LlmConfig, LlmConfigurationError
from app.llm_models import LlmUsage
from app.llm_prompts import DESIGN_VERSION, FAILURE_VERSION
from app.projects import find_project

router = APIRouter(tags=["LLM configuration"])


class UsageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    feature: str
    model: str
    prompt_version: str
    status: str
    attempts: int
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None
    created_at: datetime


@router.get("/llm/settings")
def llm_settings():
    try:
        config = LlmConfig.from_environment()
    except LlmConfigurationError as exc:
        return {"provider": "invalid", "ready": False, "message": str(exc), "model": None}
    error = config.readiness_error()
    return {"provider": config.provider, "ready": error is None, "message": error,
            "model": config.model if config.provider == "openai" else None,
            "timeout_seconds": config.timeout_seconds, "max_retries": config.max_retries,
            "max_output_tokens": config.max_output_tokens,
            "prompt_versions": {"test_design": DESIGN_VERSION, "failure_analysis": FAILURE_VERSION}}


@router.get("/projects/{project_id}/llm-usage")
def llm_usage(project_id: str, session: Session = Depends(get_session)):
    find_project(project_id, session)
    records = session.scalars(select(LlmUsage).where(LlmUsage.project_id == project_id)
                              .order_by(LlmUsage.created_at.desc(), LlmUsage.id.desc())).all()
    known = [record for record in records if record.total_tokens is not None]
    return {"calls": len(records), "known_token_calls": len(known),
            "input_tokens": sum(record.input_tokens or 0 for record in known),
            "output_tokens": sum(record.output_tokens or 0 for record in known),
            "total_tokens": sum(record.total_tokens or 0 for record in known),
            "recent": [UsageRead.model_validate(record) for record in records[:50]]}
