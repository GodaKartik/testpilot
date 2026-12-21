import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from openai import OpenAI, RateLimitError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_session
from app.failure_provider import FailureAdvice
from app.generation_provider import AnalysisOutput, MockProvider
from app.llm_client import LlmProviderError, OpenAIStructuredClient, UsageEvent
from app.llm_config import LlmConfig, LlmConfigurationError
from app.main import app


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in ("TESTPILOT_LLM_PROVIDER", "TESTPILOT_ALLOW_PAID_LLM", "TESTPILOT_OPENAI_MODEL",
                 "OPENAI_API_KEY", "TESTPILOT_OPENAI_TIMEOUT_SECONDS", "TESTPILOT_OPENAI_MAX_RETRIES",
                 "TESTPILOT_OPENAI_MAX_OUTPUT_TOKENS"):
        monkeypatch.delenv(name, raising=False)


def configured(monkeypatch):
    monkeypatch.setenv("TESTPILOT_LLM_PROVIDER", "openai")
    monkeypatch.setenv("TESTPILOT_ALLOW_PAID_LLM", "true")
    monkeypatch.setenv("TESTPILOT_OPENAI_MODEL", "test-model")
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-key")


@pytest.fixture
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def test_configuration_defaults_and_opt_in(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-key")
    assert LlmConfig.from_environment().provider == "mock"
    monkeypatch.setenv("TESTPILOT_LLM_PROVIDER", "openai")
    assert LlmConfig.from_environment().readiness_error()
    configured(monkeypatch)
    config = LlmConfig.from_environment()
    assert config.readiness_error() is None
    assert "offline-test-key" not in repr(config)
    monkeypatch.setenv("TESTPILOT_OPENAI_MAX_RETRIES", "4")
    with pytest.raises(LlmConfigurationError):
        LlmConfig.from_environment()


def test_real_sdk_serializes_and_parses_without_network(monkeypatch):
    configured(monkeypatch)
    expected = MockProvider().generate("REQ-0001", "The task shall appear.")
    requests = []

    def respond(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={
            "id": "resp_test", "object": "response", "created_at": 1, "model": "test-model",
            "status": "completed", "output": [{"id": "msg_test", "type": "message",
                "role": "assistant", "status": "completed", "content": [{"type": "output_text",
                    "text": expected.model_dump_json(), "annotations": []}]}],
            "usage": {"input_tokens": 10, "output_tokens": 20, "total_tokens": 30},
        })

    sdk = OpenAI(api_key="offline-test-key", max_retries=0,
                 http_client=httpx.Client(transport=httpx.MockTransport(respond)))
    events = []
    wrapper = OpenAIStructuredClient(LlmConfig.from_environment(), events.append, sdk)
    try:
        output = wrapper.parse("test_design", "v1", "Design tests.", {"statement": "Task"}, AnalysisOutput)
    finally:
        wrapper.close()
    assert output == expected
    assert requests[0]["text"]["format"]["type"] == "json_schema"
    assert requests[0]["text"]["format"]["strict"] is True
    assert requests[0]["store"] is False
    assert events == [UsageEvent("test_design", "test-model", "v1", "completed", 1, 10, 20, 30)]


def test_retry_quota_refusal_and_invalid_response(monkeypatch):
    configured(monkeypatch)
    monkeypatch.setattr("app.llm_client.time.sleep", lambda _: None)
    config = LlmConfig.from_environment()
    output = FailureAdvice(cause="unknown", summary="Review the run.", evidence="No detail.",
                           suggested_checks=["Review the log."])
    events = []
    calls = []

    def rate_error(code):
        request = httpx.Request("POST", "https://api.openai.com/v1/responses")
        response = httpx.Response(429, request=request, headers={"retry-after": "0"})
        return RateLimitError("rate limited", response=response, body={"code": code})

    def parse(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise rate_error("rate_limit_exceeded")
        return SimpleNamespace(status="completed", output=[], output_parsed=output, usage=None)

    sdk = SimpleNamespace(responses=SimpleNamespace(parse=parse))
    wrapper = OpenAIStructuredClient(config, events.append, sdk)
    assert wrapper.parse("failure_analysis", "v1", "Review.", {}, FailureAdvice) == output
    assert events[-1].attempts == 2

    def quota(**kwargs):
        raise rate_error("insufficient_quota")

    sdk.responses.parse = quota
    with pytest.raises(LlmProviderError) as error:
        wrapper.parse("failure_analysis", "v1", "Review.", {}, FailureAdvice)
    assert error.value.status_code == 503
    assert events[-1].status == "quota" and events[-1].attempts == 1

    sdk.responses.parse = lambda **_: SimpleNamespace(status="completed",
        output=[SimpleNamespace(content=[SimpleNamespace(type="refusal")])], usage=None)
    with pytest.raises(LlmProviderError) as error:
        wrapper.parse("failure_analysis", "v1", "Review.", {}, FailureAdvice)
    assert error.value.status_code == 422 and events[-1].status == "refused"

    sdk.responses.parse = lambda **_: SimpleNamespace(status="incomplete", output=[], usage=None)
    with pytest.raises(LlmProviderError):
        wrapper.parse("failure_analysis", "v1", "Review.", {}, FailureAdvice)
    assert events[-1].status == "incomplete"

    sdk.responses.parse = lambda **_: SimpleNamespace(status="completed", output=[], output_parsed={}, usage=None)
    with pytest.raises(LlmProviderError) as error:
        wrapper.parse("failure_analysis", "v1", "Review.", {}, FailureAdvice)
    assert error.value.status_code == 502 and events[-1].status == "invalid"


def test_mock_and_disabled_provider_never_construct_openai(client, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("OpenAI client must not be created")

    monkeypatch.setattr("app.llm_providers.OpenAIStructuredClient", forbidden)
    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-key")
    assert client.get("/api/llm/settings").json()["provider"] == "mock"
    project = client.post("/api/projects", json={"name": "Mock"}).json()["id"]
    base = f"/api/projects/{project}"
    assert client.post(f"{base}/test-design/generate").status_code == 200
    monkeypatch.setenv("TESTPILOT_LLM_PROVIDER", "openai")
    assert not client.get("/api/llm/settings").json()["ready"]
    assert client.post(f"{base}/test-design/generate").status_code == 503
    assert client.get(f"{base}/llm-usage").json()["calls"] == 0


def test_openai_routing_and_usage_are_project_scoped(client, monkeypatch):
    configured(monkeypatch)
    calls = []

    class OfflineClient:
        def __init__(self, config, record):
            self.record = record

        def parse(self, feature, version, instructions, payload, output_type):
            calls.append((feature, payload))
            self.record(UsageEvent(feature, "test-model", version, "completed", 1, 4, 6, 10))
            if output_type is AnalysisOutput:
                return MockProvider().generate(payload["requirement_id"], payload["statement"])
            return FailureAdvice(cause="assertion", summary="Check the expected value.",
                                 evidence="The assertion failed.", suggested_checks=["Review the result."])

        def close(self):
            pass

    monkeypatch.setattr("app.llm_providers.OpenAIStructuredClient", OfflineClient)
    project = client.post("/api/projects", json={"name": "Offline"}).json()["id"]
    base = f"/api/projects/{project}"
    settings = client.get("/api/llm/settings").json()
    assert settings["ready"] and settings["model"] == "test-model"
    assert "offline-test-key" not in json.dumps(settings)
    client.post(f"{base}/documents", params={"filename": "spec.txt"}, content=b"The task shall appear.")
    req = client.get(f"{base}/requirements").json()[0]
    client.put(f"{base}/requirements/{req['id']}", json={"statement": req["statement"], "status": "approved"})
    assert client.post(f"{base}/test-design/generate").json()["generated"] == 1
    design = client.get(f"{base}/test-design").json()[0]
    assert design["run"]["provider"] == "openai"
    case = design["cases"][0]
    update = {key: case[key] for key in ("title", "reason", "steps", "expected", "category", "priority")}
    client.put(f"{base}/test-design/cases/{case['id']}", json={**update, "status": "approved"})
    client.put(f"{base}/automation/cases/{case['id']}", json={"flow": "add_task"})
    suite = client.post(f"{base}/automation/suites", json={"name": "Suite", "case_ids": [case["id"]]}).json()
    monkeypatch.setattr("app.automation.execute_suite", lambda _: (
        "completed", [{"case_id": case["id"], "code": case["code"], "status": "FAIL",
                       "message": "Expected value", "elapsed_ms": 1}], "", {}))
    run = client.post(f"{base}/automation/suites/{suite['id']}/run").json()
    analysis = client.post(f"{base}/runs/{run['id']}/failure-analysis")
    assert analysis.status_code == 201
    assert analysis.json()["provider"] == "openai"
    assert [feature for feature, _ in calls] == ["test_design", "failure_analysis"]
    usage = client.get(f"{base}/llm-usage").json()
    assert usage["calls"] == 2 and usage["total_tokens"] == 20
    other = client.post("/api/projects", json={"name": "Other"}).json()["id"]
    assert client.get(f"/api/projects/{other}/llm-usage").json()["calls"] == 0
