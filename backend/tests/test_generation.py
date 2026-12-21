import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_session
from app.generation_provider import AnalysisOutput, MockProvider
from app.main import app


@pytest.fixture
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)

    def override_session():
        with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def setup_requirement(client):
    project = client.post("/api/projects", json={"name": "Portal"}).json()["id"]
    base = f"/api/projects/{project}"
    client.post(f"{base}/documents", params={"filename": "spec.txt"},
                content=b"The portal shall display an error for invalid input.")
    requirement = client.get(f"{base}/requirements").json()[0]
    return base, requirement


def test_generation_review_and_revisions(client):
    base, requirement = setup_requirement(client)
    design = f"{base}/test-design"
    assert client.post(f"{design}/generate").json() == {"generated": 0, "unchanged": 0}
    req_path = f"{base}/requirements/{requirement['id']}"
    client.put(req_path, json={"statement": requirement["statement"], "status": "approved"})
    assert client.post(f"{design}/generate").json() == {"generated": 1, "unchanged": 0}
    assert client.post(f"{design}/generate").json() == {"generated": 0, "unchanged": 1}
    analysis = client.get(design).json()[0]
    assert analysis["current"]
    assert analysis["run"]["provider"] == "mock"
    assert analysis["requirement_id"] == requirement["id"]
    case = analysis["cases"][0]
    assert case["criteria"][0]["id"] == analysis["criteria"][0]["id"]
    assert case["scenario_id"] == analysis["scenarios"][0]["id"]
    payload = {key: case[key] for key in ("title", "reason", "steps", "expected", "category", "priority")}
    payload["status"] = "approved"
    path = f"{design}/cases/{case['id']}"
    assert client.put(path, json=payload).json()["status"] == "approved"

    client.put(req_path, json={"statement": "The portal shall display a clear error for invalid input.", "status": "approved"})
    assert not client.get(design).json()[0]["current"]
    assert client.put(path, json=payload).status_code == 409
    assert client.post(f"{design}/generate").json()["generated"] == 1
    revisions = client.get(design).json()
    assert len(revisions) == 2
    assert not revisions[0]["current"] and revisions[1]["current"]
    assert revisions[0]["cases"][0]["status"] == "approved"
    assert revisions[1]["cases"][0]["status"] == "draft"
    assert revisions[1]["cases"][0]["code"] != case["code"]


def test_case_scope_and_validation(client):
    base, requirement = setup_requirement(client)
    client.put(f"{base}/requirements/{requirement['id']}",
               json={"statement": requirement["statement"], "status": "approved"})
    client.post(f"{base}/test-design/generate")
    case = client.get(f"{base}/test-design").json()[0]["cases"][0]
    payload = {key: case[key] for key in ("title", "reason", "steps", "expected", "category", "priority", "status")}
    other = client.post("/api/projects", json={"name": "Other"}).json()["id"]
    assert client.put(f"/api/projects/{other}/test-design/cases/{case['id']}", json=payload).status_code == 404
    payload["steps"] = [" "]
    assert client.put(f"{base}/test-design/cases/{case['id']}", json=payload).status_code == 422


def test_mock_output_is_repeatable_and_checks_links():
    provider = MockProvider()
    output = provider.generate("REQ-0001", "The page shall load quickly.")
    assert output == provider.generate("REQ-0001", "The page shall load quickly.")
    assert output.questions
    invalid = output.model_dump()
    invalid["cases"][0]["criterion_keys"] = ["missing"]
    with pytest.raises(ValidationError):
        AnalysisOutput.model_validate(invalid)


def test_explicit_regeneration_preserves_previous_revision(client):
    base, requirement = setup_requirement(client)
    client.put(f"{base}/requirements/{requirement['id']}",
               json={"statement": requirement["statement"], "status": "approved"})
    design = f"{base}/test-design"
    assert client.post(f"{design}/generate").json()["generated"] == 1
    assert client.post(f"{design}/generate").json()["unchanged"] == 1
    assert client.post(f"{design}/generate", params={"regenerate": "true"}).json()["generated"] == 1
    revisions = client.get(design).json()
    assert len(revisions) == 2
    assert not revisions[0]["current"] and revisions[1]["current"]
    assert revisions[1]["cases"][0]["status"] == "draft"
