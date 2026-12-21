from io import BytesIO
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from robot import run
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_session
from app.main import app
from app.robot_adapter import RobotFrameworkAdapter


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


def approved_case(client):
    project = client.post("/api/projects", json={"name": "Task board"}).json()["id"]
    base = f"/api/projects/{project}"
    client.post(f"{base}/documents", params={"filename": "tasks.txt"},
                content=b"The task board shall allow adding a task.")
    req = client.get(f"{base}/requirements").json()[0]
    client.put(f"{base}/requirements/{req['id']}", json={"statement": req["statement"], "status": "approved"})
    client.post(f"{base}/test-design/generate")
    case = client.get(f"{base}/test-design").json()[0]["cases"][0]
    update = {key: case[key] for key in ("title", "reason", "steps", "expected", "category", "priority")}
    update["status"] = "approved"
    assert client.put(f"{base}/test-design/cases/{case['id']}", json=update).status_code == 200
    return base, case, update


def test_suite_generation_traceability_and_staleness(client):
    base, case, update = approved_case(client)
    assert client.get(f"{base}/automation").json()["cases"][0]["flow"] is None
    assert client.post(f"{base}/automation/suites", json={"name": "Suite", "case_ids": [case["id"]]}).status_code == 422
    assert client.put(f"{base}/automation/cases/{case['id']}", json={"flow": "unknown"}).status_code == 422
    assert client.put(f"{base}/automation/cases/{case['id']}", json={"flow": "add_task"}).status_code == 200
    response = client.post(f"{base}/automation/suites", json={"name": "Suite", "case_ids": [case["id"]]})
    assert response.status_code == 201
    suite = response.json()
    url = f"{base}/automation/suites/{suite['id']}"
    files = client.get(url).json()["files"]
    assert case["code"] in files["suite.robot"]
    assert case["criteria"][0]["code"] in files["suite.robot"]
    with ZipFile(BytesIO(client.get(f"{url}/download").content)) as archive:
        assert set(archive.namelist()) == {"suite.robot", "resources.robot", "manifest.json"}
    other = client.post("/api/projects", json={"name": "Other"}).json()["id"]
    assert client.get(f"/api/projects/{other}/automation/suites/{suite['id']}").status_code == 404
    update["expected"] = "A different expected result."
    assert client.put(f"{base}/test-design/cases/{case['id']}", json=update).status_code == 200
    assert client.get(f"{base}/automation").json()["suites"][0]["stale"] is True
    assert client.post(f"{url}/run").status_code == 409


def test_execution_persists_results_and_artifacts(client, monkeypatch):
    base, case, _ = approved_case(client)
    client.put(f"{base}/automation/cases/{case['id']}", json={"flow": "add_task"})
    suite = client.post(f"{base}/automation/suites", json={"name": "Suite", "case_ids": [case["id"]]}).json()
    def execute(_suite):
        return "completed", [{"case_id": case["id"], "code": case["code"], "status": "FAIL",
                              "message": "Assertion failed", "elapsed_ms": 15}], "", {"log.html": "<p>Log</p>"}
    monkeypatch.setattr("app.automation.execute_suite", execute)
    response = client.post(f"{base}/automation/suites/{suite['id']}/run")
    assert response.status_code == 200
    run_result = response.json()
    assert run_result["results"][0]["status"] == "FAIL"
    assert run_result["artifacts"] == ["log.html"]
    assert client.get(f"{base}/automation").json()["runs"][0]["id"] == run_result["id"]
    matrix = client.get(f"{base}/traceability").json()
    execution = matrix["requirements"][0]["criteria"][0]["cases"][0]["executions"][0]
    assert execution["id"] == run_result["id"] and execution["status"] == "FAIL"
    assert client.get(f"{base}/automation/runs/{run_result['id']}/artifacts/log.html").text == "<p>Log</p>"
    assert client.get(f"{base}/automation/runs/{run_result['id']}/artifacts/missing").status_code == 404


def test_generated_robot_suites_resolve_keywords_in_dry_run(tmp_path):
    cases = [{"code": f"TC-0001-{i:02d}", "requirement_code": "REQ-0001",
              "criterion_codes": ["AC-0001-01"], "category": "positive", "priority": "medium", "flow": flow}
             for i, flow in enumerate(("add_task", "complete_task", "filter_completed"), 1)]
    for filename, content in RobotFrameworkAdapter().render(cases).items():
        (tmp_path / filename).write_text(content, encoding="utf-8")
    status = run(str(tmp_path / "suite.robot"), dryrun=True, variable=["BASE_URL:http://localhost"],
                 output="NONE", log="NONE", report="NONE")
    assert status == 0
