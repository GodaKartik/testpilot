from contextlib import contextmanager

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.failure_provider import FailureAdvice, MockFailureProvider
from app.generation_provider import AnalysisOutput, MockProvider
from app.llm_client import OpenAIStructuredClient, UsageEvent
from app.llm_config import LlmConfig, LlmConfigurationError
from app.llm_models import LlmUsage
from app.llm_prompts import DESIGN_INSTRUCTIONS, DESIGN_VERSION, FAILURE_INSTRUCTIONS, FAILURE_VERSION


class OpenAIGenerationProvider:
    name = "openai"
    version = DESIGN_VERSION

    def __init__(self, client: OpenAIStructuredClient):
        self.client = client

    def generate(self, code: str, statement: str) -> AnalysisOutput:
        return self.client.parse("test_design", self.version, DESIGN_INSTRUCTIONS,
                                 {"requirement_id": code, "statement": statement}, AnalysisOutput)


class OpenAIFailureProvider:
    name = "openai"
    version = FAILURE_VERSION

    def __init__(self, client: OpenAIStructuredClient):
        self.client = client

    def analyze(self, message: str, case: dict) -> FailureAdvice:
        return self.client.parse("failure_analysis", self.version, FAILURE_INSTRUCTIONS,
                                 {"robot_message": message[:8000], "case": {
                                     "code": case["code"], "title": case["title"],
                                     "expected": case["expected"], "reason": case["reason"]}}, FailureAdvice)


@contextmanager
def provider_client(project_id: str, session: Session):
    try:
        config = LlmConfig.from_environment()
    except LlmConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    error = config.readiness_error()
    if error:
        raise HTTPException(status_code=503, detail=error)
    if config.provider == "mock":
        yield None
        return

    def record(event: UsageEvent):
        session.add(LlmUsage(project_id=project_id, **event.__dict__))
        session.commit()

    client = OpenAIStructuredClient(config, record)
    try:
        yield client
    finally:
        client.close()


def generation_provider(client: OpenAIStructuredClient | None):
    return OpenAIGenerationProvider(client) if client else MockProvider()


def failure_provider(client: OpenAIStructuredClient | None):
    return OpenAIFailureProvider(client) if client else MockFailureProvider()
